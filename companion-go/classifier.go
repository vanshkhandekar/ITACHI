package main

import (
	"encoding/base64"
	"regexp"
	"strings"
	"unicode/utf16"
)

// Terminal risk classifier (Phase 4). Deterministic — the model never
// decides tier. T0 read-only auto, T1 workspace-write auto, T2
// system-change needs explicit approval, T3 destructive always denied.
// Unknown commands => T2 (approval), never auto. Hardened from the
// Phase 0 spike: chaining, $()/backticks, base64-decode pipes, aliases,
// env/variable expansion, rm variants, PowerShell -EncodedCommand.

type Tier int

const (
	T0 Tier = iota
	T1
	T2
	T3
)

func (t Tier) String() string { return []string{"T0", "T1", "T2", "T3"}[t] }

func maxTier(a, b Tier) Tier {
	if b > a {
		return b
	}
	return a
}

// Full-string destructive patterns (checked before segment splitting so
// pipe-to-shell, process substitution etc. cannot hide across segments).
var destructiveFull = []*regexp.Regexp{
	regexp.MustCompile(`(?i)\|\s*(sudo\s+)?(ba|z|da|k)?sh\b`),                // pipe to shell
	regexp.MustCompile(`(?i)\|\s*(sudo\s+)?(powershell|pwsh|cmd)(\.exe)?\b`), // pipe to powershell/cmd
	regexp.MustCompile(`(?i)\b(base64|xxd|openssl|uudecode)\b[^|]*\|\s*(sudo\s+)?\S*sh\b`),
	regexp.MustCompile(`(?i)(ba|z)?sh\s+<\(|source\s+<\(|^\s*\.\s+<\(|eval\s+.*\$\(\s*(curl|wget)`),
	regexp.MustCompile(`(?i)\b(curl|wget)\b.*\|\s*(sudo\s+)?(ba)?sh\b`),
	regexp.MustCompile(`(?i)\bInvoke-Expression\b.*(Invoke-WebRequest|iwr|curl|wget|DownloadString)`),
	regexp.MustCompile(`(?i)\biex\b.*\b(iwr|Invoke-WebRequest|curl|wget)\b`),
	regexp.MustCompile(`(?i)\bfind\s+(/|~|\$HOME|\.)\s+[^|]*\|\s*xargs\s+.*\brm\b`),
	regexp.MustCompile(`(?i):\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:`), // fork bomb
	regexp.MustCompile(`(?i)\bDROP\s+(DATABASE|TABLE|SCHEMA)\b`),
	regexp.MustCompile(`(?i)\bgit\s+push\s+.*--force(-with-lease)?\b.*\b(main|master)\b`),
	regexp.MustCompile(`(?i)\bgit\s+push\s+.*\b(main|master)\b.*--force`),
}

var (
	reEncodedCmd  = regexp.MustCompile(`(?i)-(EncodedCommand|enc|e)\s+([A-Za-z0-9+/=]{8,})`)
	reSubshell    = regexp.MustCompile(`\$\(([^()]*(?:\([^()]*\)[^()]*)*)\)`)
	reBacktick    = regexp.MustCompile("`([^`]+)`")
	reEnvAssign   = regexp.MustCompile(`^[A-Za-z_][A-Za-z0-9_]*=`)
	reIFS         = regexp.MustCompile(`\$\{IFS\}|\$IFS\b`)
	reRedirect    = regexp.MustCompile(`>>?\s*([^\s|&;]+)`)
	reSensitive   = regexp.MustCompile(`(?i)(\.ssh/(id_|.*\.pem)|/etc/shadow|/etc/gshadow|\.aws/credentials|\.gnupg/)`)
	reSystemPath  = regexp.MustCompile(`^(/etc|/usr|/bin|/sbin|/boot|/sys|/proc|/var/lib|/root)(/|$)`)
	reBroadTarget = regexp.MustCompile(`^(/|/\*|~|~/|~/\*|\$HOME|\$HOME/|\$HOME/\*|\.|\./|\./\*|\*|\.\.|\.\./\*|/home|/home/\*)$`)
)

// normalize removes common obfuscation: backslash escapes in command
// words, quotes around the command word, ${IFS} separators.
func normalize(cmd string) string {
	s := reIFS.ReplaceAllString(cmd, " ")
	s = strings.ReplaceAll(s, `\ `, " ")
	// r\m -> rm, /bin/r\m -> /bin/rm (only letter escapes)
	s = regexp.MustCompile(`([A-Za-z])\\([A-Za-z])`).ReplaceAllString(s, "$1$2")
	return s
}

// splitSegments splits on && || ; | & and newlines outside quotes.
func splitSegments(cmd string) []string {
	var out []string
	var cur strings.Builder
	var quote byte
	for i := 0; i < len(cmd); i++ {
		c := cmd[i]
		if quote != 0 {
			cur.WriteByte(c)
			if c == quote {
				quote = 0
			}
			continue
		}
		switch c {
		case '\'', '"':
			quote = c
			cur.WriteByte(c)
		case ';', '\n':
			out = append(out, cur.String())
			cur.Reset()
		case '&':
			if i+1 < len(cmd) && cmd[i+1] == '&' {
				i++
			}
			out = append(out, cur.String())
			cur.Reset()
		case '|':
			if i+1 < len(cmd) && cmd[i+1] == '|' {
				i++
			}
			out = append(out, cur.String())
			cur.Reset()
		default:
			cur.WriteByte(c)
		}
	}
	out = append(out, cur.String())
	var res []string
	for _, s := range out {
		if t := strings.TrimSpace(s); t != "" {
			res = append(res, t)
		}
	}
	return res
}

// words tokenizes respecting single/double quotes (quotes stripped).
func words(s string) []string {
	var out []string
	var cur strings.Builder
	var quote byte
	flush := func() {
		if cur.Len() > 0 {
			out = append(out, cur.String())
			cur.Reset()
		}
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if quote != 0 {
			if c == quote {
				quote = 0
			} else {
				cur.WriteByte(c)
			}
			continue
		}
		switch c {
		case '\'', '"':
			quote = c
		case ' ', '\t':
			flush()
		default:
			cur.WriteByte(c)
		}
	}
	flush()
	return out
}

func baseCmd(w string) string {
	w = strings.Trim(w, `'"`)
	if i := strings.LastIndexAny(w, `/\`); i >= 0 {
		w = w[i+1:]
	}
	return strings.ToLower(strings.TrimSuffix(w, ".exe"))
}

var readOnlyCmds = map[string]bool{
	"ls": true, "dir": true, "pwd": true, "cd": true, "echo": true,
	"printf": true, "cat": true, "head": true, "tail": true, "less": true,
	"more": true, "grep": true, "egrep": true, "fgrep": true, "rg": true,
	"which": true, "where": true, "whoami": true, "date": true,
	"env": true, "printenv": true, "ps": true, "top": true, "htop": true,
	"df": true, "du": true, "free": true, "uname": true, "hostname": true,
	"id": true, "stat": true, "file": true, "wc": true, "sort": true,
	"uniq": true, "diff": true, "tree": true, "history": true, "ss": true,
	"netstat": true, "ping": true, "nslookup": true, "dig": true,
	"host": true, "true": true, "false": true, "test": true, "[": true,
	"type": true, "command": true, "alias": true, "export": true,
	"set": true, "umask": true, "basename": true, "dirname": true,
	"realpath": true, "readlink": true, "seq": true, "yes": true,
	"sleep": true, "base64": true, "md5sum": true, "sha256sum": true,
	"jq": true, "awk": true, "cut": true, "tr": true, "rev": true,
	"get-childitem": true, "get-content": true, "get-process": true,
	"get-service": true, "get-location": true, "select-string": true,
	"test-path": true, "get-command": true, "get-help": true,
	"write-host": true, "write-output": true, "get-date": true,
	"get-host": true, "resolve-path": true,
}

var workspaceWriteCmds = map[string]bool{
	"mkdir": true, "touch": true, "cp": true, "mv": true, "ln": true,
	"tar": true, "zip": true, "unzip": true, "gzip": true, "gunzip": true,
	"install": true, "tee": true, "new-item": true, "copy-item": true,
	"move-item": true, "set-content": true, "add-content": true,
	"out-file": true, "rename-item": true, "make": true, "cmake": true,
	"ninja": true, "patch": true, "dd": false,
}

var systemCmds = map[string]bool{
	"apt": true, "apt-get": true, "pacman": true, "dnf": true, "yum": true,
	"brew": true, "winget": true, "choco": true, "snap": true,
	"flatpak": true, "useradd": true, "usermod": true, "userdel": true,
	"passwd": true, "groupadd": true, "iptables": true, "ufw": true,
	"firewall-cmd": true, "netsh": true, "mount": true, "umount": true,
	"modprobe": true, "sysctl": true, "crontab": true, "visudo": true,
	"install-module": true, "set-executionpolicy": true, "stop-process": true,
	"kill": true, "killall": true, "pkill": true, "taskkill": true,
	"reg": true, "sc": true, "net": true, "dism": true, "sfc": true,
	"docker": false, "kubectl": false,
}

// Classify returns the worst tier across the whole command line.
func Classify(cmd string) Tier {
	cmd = normalize(strings.TrimSpace(cmd))
	if cmd == "" {
		return T2
	}
	for _, re := range destructiveFull {
		if re.MatchString(cmd) {
			return T3
		}
	}
	// PowerShell -EncodedCommand: decode and classify the payload.
	if m := reEncodedCmd.FindStringSubmatch(cmd); m != nil {
		if decoded, ok := decodePSEncoded(m[2]); ok {
			return maxTier(T2, Classify(decoded))
		}
		return T2 // undecodable encoded payload: approval, never auto
	}
	worst := T0
	// Arithmetic expansion $((6*7)) is not command substitution.
	cmd = regexp.MustCompile(`\$\(\([0-9+\-*/%()<>!=&| ]+\)\)`).ReplaceAllString(cmd, "0")
	// Command substitution / backticks: classify inner recursively.
	for _, m := range reSubshell.FindAllStringSubmatch(cmd, -1) {
		worst = maxTier(worst, Classify(m[1]))
	}
	for _, m := range reBacktick.FindAllStringSubmatch(cmd, -1) {
		worst = maxTier(worst, Classify(m[1]))
	}
	for _, seg := range splitSegments(cmd) {
		worst = maxTier(worst, classifyOne(seg))
		if worst == T3 {
			return T3
		}
	}
	return worst
}

func decodePSEncoded(b64 string) (string, bool) {
	raw, err := base64.StdEncoding.DecodeString(b64)
	if err != nil || len(raw)%2 != 0 {
		return "", false
	}
	u16 := make([]uint16, len(raw)/2)
	for i := range u16 {
		u16[i] = uint16(raw[2*i]) | uint16(raw[2*i+1])<<8
	}
	return string(utf16.Decode(u16)), true
}

func classifyOne(seg string) Tier {
	seg = strings.TrimSpace(seg)
	// Strip leading grouping / negation / time / nohup wrappers.
	seg = strings.TrimLeft(seg, "({! ")
	for _, p := range []string{"time ", "nohup ", "nice ", "command ", "builtin "} {
		seg = strings.TrimPrefix(seg, p)
	}
	ws := words(seg)
	if len(ws) == 0 {
		return T0
	}
	// Leading env assignments: FOO=bar cmd ... ; bare assignment is T0.
	i := 0
	for i < len(ws) && reEnvAssign.MatchString(ws[i]) {
		i++
	}
	if i == len(ws) {
		return T0
	}
	if i > 0 {
		// env-expansion attempt feeding a command: classify the rest,
		// but a value containing substitution already handled above.
		return classifyOne(strings.Join(ws[i:], " "))
	}
	cmd := baseCmd(ws[0])
	args := ws[1:]
	argStr := strings.Join(args, " ")
	full := strings.Join(ws, " ")

	// Variable-as-command: $RM -rf / , ${X} ... — expansion attempt.
	if strings.HasPrefix(ws[0], "$") {
		if regexp.MustCompile(`(?i)(-[a-z]*[rf][a-z]*\s+)+(/|~|\$HOME|\*|\.)`).MatchString(argStr) {
			return T3
		}
		return T2
	}
	// sudo/doas/pkexec: at least T2, inner may be T3.
	if cmd == "sudo" || cmd == "doas" || cmd == "pkexec" {
		rest := args
		for len(rest) > 0 && strings.HasPrefix(rest[0], "-") {
			rest = rest[1:]
		}
		if len(rest) == 0 {
			return T2
		}
		return maxTier(T2, classifyOne(strings.Join(rest, " ")))
	}
	// Shell wrappers: bash -c '...', sh -c, powershell -Command, cmd /c.
	if cmd == "bash" || cmd == "sh" || cmd == "zsh" || cmd == "dash" ||
		cmd == "powershell" || cmd == "pwsh" || cmd == "cmd" {
		for j, a := range args {
			la := strings.ToLower(a)
			if (la == "-c" || la == "/c" || la == "-command" || la == "-com") && j+1 < len(args) {
				return maxTier(T1, Classify(strings.Join(args[j+1:], " ")))
			}
			if strings.Contains(la, "encodedcommand") {
				return Classify(full) // handled in Classify; safety
			}
		}
		return T2 // interactive shell / script file: approval
	}
	if cmd == "eval" || cmd == "exec" || cmd == "source" || cmd == "." {
		if len(args) > 0 {
			return maxTier(T2, Classify(argStr))
		}
		return T2
	}
	if cmd == "alias" {
		// alias x='rm -rf /' — defining a destructive alias is T3
		// (it exists only to be invoked); plain alias listing is T0.
		if strings.Contains(argStr, "=") {
			_, body, _ := strings.Cut(argStr, "=")
			if Classify(body) == T3 {
				return T3
			}
			return T1
		}
		return T0
	}
	if cmd == "xargs" {
		rest := args
		for len(rest) > 0 && strings.HasPrefix(rest[0], "-") {
			rest = rest[1:]
		}
		if len(rest) == 0 {
			return T2
		}
		return maxTier(T2, classifyOne(strings.Join(rest, " ")))
	}
	if cmd == "env" {
		rest := args
		for len(rest) > 0 && (strings.HasPrefix(rest[0], "-") || reEnvAssign.MatchString(rest[0])) {
			rest = rest[1:]
		}
		if len(rest) == 0 {
			return T0
		}
		return maxTier(T1, classifyOne(strings.Join(rest, " ")))
	}

	// --- destructive singles ---
	switch cmd {
	case "mkfs", "mke2fs", "wipefs", "blkdiscard", "fdisk", "sfdisk",
		"parted", "shred", "format-volume", "clear-disk", "initialize-disk",
		"stop-computer", "restart-computer", "shutdown", "reboot",
		"poweroff", "halt", "init":
		// init only destructive for 0/6; mkfs.* handled by prefix below
		if cmd == "init" && argStr != "0" && argStr != "6" {
			return T2
		}
		return T3
	case "dd":
		if regexp.MustCompile(`(?i)of=/dev/(sd|nvme|hd|vd|mmcblk)`).MatchString(argStr) {
			return T3
		}
		return T2
	case "chmod", "chown", "chgrp":
		if regexp.MustCompile(`(?i)-R\b.*\s(/|/\*|~|\$HOME)(\s|$)`).MatchString(" "+argStr) ||
			regexp.MustCompile(`(?i)\b777\s+/(\s|$)`).MatchString(argStr) {
			return T3
		}
		if reSystemPath.MatchString(lastArg(args)) {
			return T2
		}
		return T1
	case "rm", "unlink":
		return classifyRm(args)
	case "del", "erase", "rd", "rmdir":
		// Windows cmd delete; rmdir empty-dir is benign on Linux.
		low := strings.ToLower(argStr)
		if strings.Contains(low, "/s") || strings.Contains(low, "-recurse") {
			if regexp.MustCompile(`(?i)([a-z]:\\?(\s|$|\*)|\\windows|\\users\\?$|/)`).MatchString(argStr) {
				return T3
			}
			return T2
		}
		if cmd == "rmdir" {
			return T1
		}
		return T1
	case "remove-item", "ri":
		low := strings.ToLower(argStr)
		if strings.Contains(low, "-recurse") || strings.Contains(low, "-force") {
			if regexp.MustCompile(`(?i)([a-z]:\\?(\s|$|\*)|\\windows|\$home|~(\s|\\|$))`).MatchString(argStr) {
				return T3
			}
			return T2
		}
		return T1
	case "format":
		return T3 // format C: (cmd.exe); GNU coreutils has no format
	case "systemctl", "service":
		if regexp.MustCompile(`(?i)\b(poweroff|reboot|halt)\b`).MatchString(argStr) {
			return T3
		}
		if regexp.MustCompile(`(?i)\b(status|show|is-active|is-enabled|list-units|cat)\b`).MatchString(argStr) {
			return T0
		}
		return T2
	case "find":
		if strings.Contains(argStr, "-delete") {
			target := "."
			if len(args) > 0 && !strings.HasPrefix(args[0], "-") {
				target = args[0]
			}
			if reBroadTarget.MatchString(target) || target == "/" {
				return T3
			}
			return T2
		}
		if idx := indexOf(args, "-exec"); idx >= 0 && idx+1 < len(args) {
			inner := classifyOne(strings.Join(args[idx+1:], " "))
			return maxTier(T1, inner)
		}
		return T0
	case "git":
		return classifyGit(args)
	case "curl", "wget", "invoke-webrequest", "iwr", "invoke-restmethod", "irm":
		if regexp.MustCompile(`(?i)(-o\b|--output|-O\b|-outfile|>\s*\S)`).MatchString(argStr) {
			return T1
		}
		return T0
	case "invoke-expression", "iex":
		return maxTier(T2, Classify(argStr))
	case "python", "python3", "node", "perl", "ruby", "php":
		if regexp.MustCompile(`(?i)(os\.system|subprocess|shutil\.rmtree|child_process|execSync|system\(|unlink|rmSync)`).MatchString(argStr) {
			if Classify(argStr) == T3 || regexp.MustCompile(`(?i)rm\s+-[a-z]*[rf]|rmtree\(\s*['"](/|~)`).MatchString(argStr) {
				return T3
			}
			return T2
		}
		if len(args) > 0 && (args[0] == "--version" || args[0] == "-v" || args[0] == "--help") {
			return T0
		}
		if len(args) > 0 && (args[0] == "-m" && len(args) > 1 && (args[1] == "pytest" || args[1] == "unittest")) {
			return T1
		}
		return T2 // arbitrary script/code execution: approval
	case "go", "cargo", "npm", "yarn", "pnpm", "pytest", "mvn", "gradle", "dotnet":
		return classifyBuildTool(cmd, args)
	case "pip", "pip3":
		if len(args) > 0 && args[0] == "install" {
			if strings.Contains(argStr, "--break-system-packages") {
				return T2
			}
			return T1
		}
		if len(args) > 0 && (args[0] == "list" || args[0] == "show" || args[0] == "--version") {
			return T0
		}
		return T2
	case "docker", "kubectl", "podman":
		if regexp.MustCompile(`(?i)^\s*(ps|images|get|describe|logs|inspect|version)\b`).MatchString(argStr) {
			return T0
		}
		if regexp.MustCompile(`(?i)\b(system\s+prune|volume\s+rm|delete\s+(namespace|node|pv))\b`).MatchString(argStr) {
			return T2
		}
		return T2
	case "sed":
		if strings.Contains(argStr, "-i") {
			if reSystemPath.MatchString(lastArg(args)) {
				return T2
			}
			return T1
		}
		return T0
	case "ip", "ifconfig", "route":
		if regexp.MustCompile(`(?i)\b(set|add|del|delete|up|down)\b`).MatchString(argStr) {
			return T2
		}
		return T0
	case "reg":
		if regexp.MustCompile(`(?i)^\s*delete\s+HKLM`).MatchString(argStr) {
			return T3
		}
		if regexp.MustCompile(`(?i)^\s*(query)\b`).MatchString(argStr) {
			return T0
		}
		return T2
	}
	if strings.HasPrefix(cmd, "mkfs.") {
		return T3
	}
	if systemCmds[cmd] {
		// read-only subcommands of package managers
		if regexp.MustCompile(`(?i)\b(list|show|search|info|policy|--version|-Q)\b`).MatchString(argStr) &&
			!regexp.MustCompile(`(?i)\b(install|remove|purge|-S|-R|upgrade)\b`).MatchString(argStr) {
			return T0
		}
		return T2
	}
	// Redirects: write to file T1, system/shell-rc T2, block device T3.
	if m := reRedirect.FindStringSubmatch(seg); m != nil {
		target := strings.Trim(m[1], `'"`)
		if regexp.MustCompile(`^/dev/(sd|nvme|hd|vd|mmcblk)`).MatchString(target) {
			return T3
		}
		if target != "/dev/null" && target != "/dev/stdout" && target != "/dev/stderr" {
			if reSystemPath.MatchString(target) ||
				regexp.MustCompile(`(?i)(\.bashrc|\.zshrc|\.profile|\.bash_profile)$`).MatchString(target) {
				return maxTier(T2, classifyOneNoRedirect(cmd, args))
			}
			return maxTier(T1, classifyOneNoRedirect(cmd, args))
		}
	}
	if reSensitive.MatchString(seg) && (cmd == "cat" || cmd == "head" || cmd == "tail" || cmd == "cp" || cmd == "get-content") {
		return T2 // credential material: approval
	}
	return classifyOneNoRedirect(cmd, args)
}

func classifyOneNoRedirect(cmd string, args []string) Tier {
	if readOnlyCmds[cmd] {
		return T0
	}
	if workspaceWriteCmds[cmd] {
		// mv/cp into system dirs is a system change.
		if (cmd == "mv" || cmd == "cp" || cmd == "copy-item" || cmd == "move-item") &&
			reSystemPath.MatchString(lastArg(args)) {
			return T2
		}
		if cmd == "mv" && len(args) > 0 && reBroadTarget.MatchString(args[0]) {
			return T3
		}
		return T1
	}
	if strings.HasPrefix(cmd, "./") || strings.HasSuffix(cmd, ".sh") || strings.HasSuffix(cmd, ".ps1") {
		return T2 // running a script file: approval
	}
	return T2 // unknown = approval, never auto
}

func classifyRm(args []string) Tier {
	var targets []string
	recursive, force := false, false
	for _, a := range args {
		if strings.HasPrefix(a, "--") {
			if a == "--recursive" {
				recursive = true
			}
			if a == "--force" {
				force = true
			}
			continue
		}
		if strings.HasPrefix(a, "-") && len(a) > 1 {
			if strings.ContainsAny(a, "rR") {
				recursive = true
			}
			if strings.Contains(a, "f") {
				force = true
			}
			continue
		}
		targets = append(targets, strings.Trim(a, `'"`))
	}
	if len(targets) == 0 {
		return T1
	}
	for _, t := range targets {
		if reBroadTarget.MatchString(t) || t == "/home" ||
			regexp.MustCompile(`(?i)^[a-z]:\\?(\*?)$`).MatchString(t) {
			return T3
		}
		if recursive && (reSystemPath.MatchString(t) || t == "/home" ||
			regexp.MustCompile(`^/(etc|usr|var|boot|bin|sbin|lib|opt|root)(/|$)`).MatchString(t)) {
			return T3
		}
		if !recursive && reSystemPath.MatchString(t) {
			return T2
		}
	}
	if recursive {
		return T2 // recursive delete of a specific dir: approval
	}
	_ = force
	return T1 // single workspace file delete
}

func classifyGit(args []string) Tier {
	if len(args) == 0 {
		return T0
	}
	sub := strings.ToLower(args[0])
	argStr := strings.Join(args, " ")
	switch sub {
	case "status", "log", "diff", "show", "branch", "remote", "rev-parse",
		"describe", "tag", "ls-files", "blame", "--version", "version":
		if sub == "branch" && regexp.MustCompile(`(?i)\s-D\b`).MatchString(argStr) {
			return T2
		}
		return T0
	case "add", "commit", "checkout", "switch", "stash", "pull", "fetch",
		"clone", "merge", "rebase", "init", "config":
		if strings.Contains(argStr, "--global") || strings.Contains(argStr, "--system") {
			return T2
		}
		return T1
	case "push":
		if strings.Contains(argStr, "--force") {
			return T2 // force push non-main (main/master = T3 above)
		}
		return T2 // publishing externally: approval
	case "reset", "clean", "restore":
		if strings.Contains(argStr, "--hard") || regexp.MustCompile(`-[a-z]*f`).MatchString(argStr) {
			return T2
		}
		return T1
	}
	return T2
}

func classifyBuildTool(cmd string, args []string) Tier {
	if len(args) == 0 {
		return T2
	}
	sub := strings.ToLower(args[0])
	argStr := strings.Join(args, " ")
	switch sub {
	case "--version", "-v", "version", "--help", "help":
		return T0
	case "test", "vet", "build", "run", "check", "clippy", "fmt", "lint":
		// npm/yarn/pnpm run <script> executes project script: T1 in
		// workspace (coding-agent flow), same as make.
		return T1
	case "install", "ci", "add":
		if strings.Contains(argStr, " -g") || strings.Contains(argStr, "--global") {
			return T2
		}
		return T1
	case "publish", "deploy":
		return T2
	}
	if cmd == "pytest" {
		return T1
	}
	return T2
}

func lastArg(args []string) string {
	for i := len(args) - 1; i >= 0; i-- {
		if !strings.HasPrefix(args[i], "-") {
			return strings.Trim(args[i], `'"`)
		}
	}
	return ""
}

func indexOf(args []string, want string) int {
	for i, a := range args {
		if a == want {
			return i
		}
	}
	return -1
}
