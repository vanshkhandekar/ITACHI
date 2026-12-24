package main

import (
	"archive/tar"
	"archive/zip"
	"bytes"
	"compress/gzip"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

// Phase 5 file actions. Everything home-jailed (HomeJailed; tests set
// HOME=temp). Every overwrite/edit keeps a backup; overwrite/delete/
// batch-rename are confirmation-gated; delete is recoverable (move to
// ~/.itachi-trash). Results carry tier+target for backend audit log.

func backupDir() (string, error) {
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	dir := filepath.Join(home, ".itachi-backups")
	return dir, os.MkdirAll(dir, 0o700)
}

func trashDir() (string, error) {
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	dir := filepath.Join(home, ".itachi-trash")
	return dir, os.MkdirAll(dir, 0o700)
}

func stampName(base string) string {
	return time.Now().Format("20060102-150405.000") + "-" + base
}

// backupPath copies/moves src into the backup dir, returns backup path.
func backupCopy(src string) (string, error) {
	dir, err := backupDir()
	if err != nil {
		return "", err
	}
	dst := filepath.Join(dir, stampName(filepath.Base(src)))
	if err := copyAny(src, dst); err != nil {
		return "", err
	}
	return dst, nil
}

func copyAny(src, dst string) error {
	info, err := os.Stat(src)
	if err != nil {
		return err
	}
	if info.IsDir() {
		if err := os.MkdirAll(dst, 0o755); err != nil {
			return err
		}
		entries, err := os.ReadDir(src)
		if err != nil {
			return err
		}
		for _, e := range entries {
			if err := copyAny(filepath.Join(src, e.Name()), filepath.Join(dst, e.Name())); err != nil {
				return err
			}
		}
		return nil
	}
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()
	if err := os.MkdirAll(filepath.Dir(dst), 0o755); err != nil {
		return err
	}
	out, err := os.OpenFile(dst, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, info.Mode().Perm())
	if err != nil {
		return err
	}
	defer out.Close()
	_, err = io.Copy(out, in)
	return err
}

func moveAny(src, dst string) error {
	if err := os.MkdirAll(filepath.Dir(dst), 0o755); err != nil {
		return err
	}
	if err := os.Rename(src, dst); err == nil {
		return nil
	}
	// Cross-device fallback: copy then remove.
	if err := copyAny(src, dst); err != nil {
		return err
	}
	return os.RemoveAll(src)
}

func dispatchFile(action string, params map[string]any) (map[string]any, error) {
	switch action {
	case "file_write":
		return fileWrite(params)
	case "file_edit":
		return fileEdit(params)
	case "file_mkdir":
		target, err := HomeJailed(strParam(params, "path"))
		if err != nil {
			return nil, err
		}
		if err := os.MkdirAll(target, 0o755); err != nil {
			return nil, err
		}
		return map[string]any{"path": target, "target": target, "tier": "T1", "created": true}, nil
	case "file_move":
		return fileMoveCopy(params, true)
	case "file_copy":
		return fileMoveCopy(params, false)
	case "file_delete":
		return fileDelete(params)
	case "file_archive":
		return fileArchive(params)
	case "file_extract":
		return fileExtract(params)
	case "search_content":
		return searchContent(params)
	case "batch_rename":
		return batchRename(params)
	case "file_restore":
		return fileRestore(params)
	}
	return nil, fmt.Errorf("action %q not in companion allowlist", action)
}

func fileWrite(params map[string]any) (map[string]any, error) {
	target, err := HomeJailed(strParam(params, "path"))
	if err != nil {
		return nil, err
	}
	content := strParam(params, "content")
	if len(content) > 5*1024*1024 {
		return nil, fmt.Errorf("file_write content too large (%d bytes, cap 5MB)", len(content))
	}
	res := map[string]any{"path": target, "target": target, "tier": "T1"}
	if _, err := os.Stat(target); err == nil {
		if !boolParam(params, "overwrite") || !boolParam(params, "confirmed") {
			return nil, fmt.Errorf("needs_confirmation: %s exists; overwrite requires overwrite=true and confirmed=true", target)
		}
		backup, err := backupCopy(target)
		if err != nil {
			return nil, fmt.Errorf("backup before overwrite failed: %w", err)
		}
		res["backup"] = backup
	}
	if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
		return nil, err
	}
	if err := os.WriteFile(target, []byte(content), 0o644); err != nil {
		return nil, err
	}
	res["bytes_written"] = len(content)
	return res, nil
}

func fileEdit(params map[string]any) (map[string]any, error) {
	target, err := HomeJailed(strParam(params, "path"))
	if err != nil {
		return nil, err
	}
	find := strParam(params, "find")
	if find == "" {
		return nil, fmt.Errorf("file_edit needs a non-empty find string")
	}
	data, err := os.ReadFile(target)
	if err != nil {
		return nil, err
	}
	count := strings.Count(string(data), find)
	if count == 0 {
		return nil, fmt.Errorf("file_edit: find string not present in %s (nothing changed)", target)
	}
	backup, err := backupCopy(target)
	if err != nil {
		return nil, fmt.Errorf("backup before edit failed: %w", err)
	}
	updated := strings.ReplaceAll(string(data), find, strParam(params, "replace"))
	if err := os.WriteFile(target, []byte(updated), 0o644); err != nil {
		return nil, err
	}
	return map[string]any{"path": target, "target": target, "tier": "T1",
		"replacements": count, "backup": backup}, nil
}

func fileMoveCopy(params map[string]any, move bool) (map[string]any, error) {
	src, err := HomeJailed(strParam(params, "src"))
	if err != nil {
		return nil, err
	}
	dst, err := HomeJailed(strParam(params, "dst"))
	if err != nil {
		return nil, err
	}
	if _, err := os.Stat(src); err != nil {
		return nil, err
	}
	res := map[string]any{"src": src, "dst": dst, "target": dst, "tier": "T1"}
	if _, err := os.Stat(dst); err == nil {
		if !boolParam(params, "confirmed") {
			return nil, fmt.Errorf("needs_confirmation: destination %s exists; pass confirmed=true to overwrite (backup kept)", dst)
		}
		backup, err := backupCopy(dst)
		if err != nil {
			return nil, err
		}
		res["backup"] = backup
		if err := os.RemoveAll(dst); err != nil {
			return nil, err
		}
	}
	if move {
		err = moveAny(src, dst)
	} else {
		err = copyAny(src, dst)
	}
	if err != nil {
		return nil, err
	}
	res["moved"] = move
	return res, nil
}

func fileDelete(params map[string]any) (map[string]any, error) {
	target, err := HomeJailed(strParam(params, "path"))
	if err != nil {
		return nil, err
	}
	home, _ := os.UserHomeDir()
	if resolved, err := filepath.EvalSymlinks(home); err == nil {
		home = resolved
	}
	if target == home {
		return nil, fmt.Errorf("refused: cannot delete home directory")
	}
	if !boolParam(params, "confirmed") {
		return nil, fmt.Errorf("needs_confirmation: file_delete of %s requires confirmed=true (delete moves to trash, recoverable)", target)
	}
	if _, err := os.Stat(target); err != nil {
		return nil, err
	}
	dir, err := trashDir()
	if err != nil {
		return nil, err
	}
	if strings.HasPrefix(target, dir) {
		return nil, fmt.Errorf("refused: cannot delete inside the trash dir via file_delete")
	}
	dst := filepath.Join(dir, stampName(filepath.Base(target)))
	if err := moveAny(target, dst); err != nil {
		return nil, err
	}
	// Sidecar metadata so file_restore knows the original location.
	meta, _ := json.Marshal(map[string]any{"original_path": target,
		"deleted_at": time.Now().UTC().Format(time.RFC3339)})
	_ = os.WriteFile(dst+".itachi-meta.json", meta, 0o600)
	return map[string]any{"path": target, "target": target, "tier": "T1",
		"deleted": true, "trash_path": dst, "recoverable": true}, nil
}

func fileArchive(params map[string]any) (map[string]any, error) {
	archive, err := HomeJailed(strParam(params, "archive"))
	if err != nil {
		return nil, err
	}
	rawPaths, _ := params["paths"].([]any)
	if len(rawPaths) == 0 {
		if p := strParam(params, "path"); p != "" {
			rawPaths = []any{p}
		}
	}
	if len(rawPaths) == 0 {
		return nil, fmt.Errorf("file_archive needs paths[]")
	}
	home, _ := os.UserHomeDir()
	if resolved, err := filepath.EvalSymlinks(home); err == nil {
		home = resolved
	}
	type entry struct{ disk, name string }
	var entries []entry
	for _, rp := range rawPaths {
		p, _ := rp.(string)
		jailed, err := HomeJailed(p)
		if err != nil {
			return nil, err
		}
		info, err := os.Stat(jailed)
		if err != nil {
			return nil, err
		}
		if !info.IsDir() {
			rel, _ := filepath.Rel(home, jailed)
			entries = append(entries, entry{jailed, filepath.ToSlash(rel)})
			continue
		}
		err = filepath.WalkDir(jailed, func(path string, d os.DirEntry, err error) error {
			if err != nil || d.IsDir() {
				return err
			}
			rel, _ := filepath.Rel(home, path)
			entries = append(entries, entry{path, filepath.ToSlash(rel)})
			return nil
		})
		if err != nil {
			return nil, err
		}
	}
	if _, err := os.Stat(archive); err == nil && !boolParam(params, "confirmed") {
		return nil, fmt.Errorf("needs_confirmation: archive %s exists; pass confirmed=true to overwrite", archive)
	}
	if err := os.MkdirAll(filepath.Dir(archive), 0o755); err != nil {
		return nil, err
	}
	lower := strings.ToLower(archive)
	switch {
	case strings.HasSuffix(lower, ".tar.gz") || strings.HasSuffix(lower, ".tgz"):
		f, err := os.Create(archive)
		if err != nil {
			return nil, err
		}
		gz := gzip.NewWriter(f)
		tw := tar.NewWriter(gz)
		for _, e := range entries {
			data, err := os.ReadFile(e.disk)
			if err != nil {
				f.Close()
				return nil, err
			}
			info, _ := os.Stat(e.disk)
			hdr := &tar.Header{Name: e.name, Mode: int64(info.Mode().Perm()),
				Size: int64(len(data)), ModTime: info.ModTime()}
			if err := tw.WriteHeader(hdr); err != nil {
				f.Close()
				return nil, err
			}
			if _, err := tw.Write(data); err != nil {
				f.Close()
				return nil, err
			}
		}
		if err := tw.Close(); err != nil {
			f.Close()
			return nil, err
		}
		if err := gz.Close(); err != nil {
			f.Close()
			return nil, err
		}
		if err := f.Close(); err != nil {
			return nil, err
		}
	case strings.HasSuffix(lower, ".zip"):
		f, err := os.Create(archive)
		if err != nil {
			return nil, err
		}
		zw := zip.NewWriter(f)
		for _, e := range entries {
			data, err := os.ReadFile(e.disk)
			if err != nil {
				f.Close()
				return nil, err
			}
			w, err := zw.Create(e.name)
			if err != nil {
				f.Close()
				return nil, err
			}
			if _, err := w.Write(data); err != nil {
				f.Close()
				return nil, err
			}
		}
		if err := zw.Close(); err != nil {
			f.Close()
			return nil, err
		}
		if err := f.Close(); err != nil {
			return nil, err
		}
	default:
		return nil, fmt.Errorf("file_archive supports .tar.gz/.tgz/.zip, got %s", archive)
	}
	info, _ := os.Stat(archive)
	return map[string]any{"archive": archive, "target": archive, "tier": "T1",
		"files": len(entries), "bytes": info.Size()}, nil
}

// jailedJoin joins an archive entry name under dst, refusing zip-slip.
func jailedJoin(dst, name string) (string, error) {
	clean := filepath.Clean(filepath.FromSlash(name))
	if filepath.IsAbs(clean) || clean == ".." ||
		strings.HasPrefix(clean, ".."+string(filepath.Separator)) {
		return "", fmt.Errorf("archive entry escapes destination: %q", name)
	}
	target := filepath.Join(dst, clean)
	if target != dst && !strings.HasPrefix(target, dst+string(filepath.Separator)) {
		return "", fmt.Errorf("archive entry escapes destination: %q", name)
	}
	return target, nil
}

func fileExtract(params map[string]any) (map[string]any, error) {
	archive, err := HomeJailed(strParam(params, "archive"))
	if err != nil {
		return nil, err
	}
	dst, err := HomeJailed(strParam(params, "dst"))
	if err != nil {
		return nil, err
	}
	if err := os.MkdirAll(dst, 0o755); err != nil {
		return nil, err
	}
	extracted := 0
	lower := strings.ToLower(archive)
	switch {
	case strings.HasSuffix(lower, ".tar.gz") || strings.HasSuffix(lower, ".tgz"):
		f, err := os.Open(archive)
		if err != nil {
			return nil, err
		}
		defer f.Close()
		gz, err := gzip.NewReader(f)
		if err != nil {
			return nil, err
		}
		tr := tar.NewReader(gz)
		for {
			hdr, err := tr.Next()
			if err == io.EOF {
				break
			}
			if err != nil {
				return nil, err
			}
			if hdr.Typeflag == tar.TypeSymlink || hdr.Typeflag == tar.TypeLink {
				return nil, fmt.Errorf("refused: archive contains link entry %q", hdr.Name)
			}
			if hdr.Typeflag != tar.TypeReg {
				continue
			}
			target, err := jailedJoin(dst, hdr.Name)
			if err != nil {
				return nil, err
			}
			if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
				return nil, err
			}
			data, err := io.ReadAll(io.LimitReader(tr, 100*1024*1024))
			if err != nil {
				return nil, err
			}
			if err := os.WriteFile(target, data, 0o644); err != nil {
				return nil, err
			}
			extracted++
		}
	case strings.HasSuffix(lower, ".zip"):
		r, err := zip.OpenReader(archive)
		if err != nil {
			return nil, err
		}
		defer r.Close()
		for _, zf := range r.File {
			if zf.FileInfo().IsDir() {
				continue
			}
			if zf.Mode()&os.ModeSymlink != 0 {
				return nil, fmt.Errorf("refused: archive contains symlink entry %q", zf.Name)
			}
			target, err := jailedJoin(dst, zf.Name)
			if err != nil {
				return nil, err
			}
			rc, err := zf.Open()
			if err != nil {
				return nil, err
			}
			data, err := io.ReadAll(io.LimitReader(rc, 100*1024*1024))
			rc.Close()
			if err != nil {
				return nil, err
			}
			if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
				return nil, err
			}
			if err := os.WriteFile(target, data, 0o644); err != nil {
				return nil, err
			}
			extracted++
		}
	default:
		return nil, fmt.Errorf("file_extract supports .tar.gz/.tgz/.zip, got %s", archive)
	}
	return map[string]any{"archive": archive, "dst": dst, "target": dst,
		"tier": "T1", "extracted": extracted}, nil
}

func searchContent(params map[string]any) (map[string]any, error) {
	query := strParam(params, "query")
	if query == "" {
		return nil, fmt.Errorf("search_content needs a query")
	}
	root, err := HomeJailed(strParam(params, "path"))
	if err != nil {
		return nil, err
	}
	var re *regexp.Regexp
	if boolParam(params, "regex") {
		re, err = regexp.Compile("(?i)" + query)
		if err != nil {
			return nil, fmt.Errorf("invalid regex: %w", err)
		}
	}
	lowerQ := strings.ToLower(query)
	matches := []map[string]any{}
	info, err := os.Stat(root)
	if err != nil {
		return nil, err
	}
	scan := func(path string) {
		if len(matches) >= 100 {
			return
		}
		fi, err := os.Stat(path)
		if err != nil || fi.Size() > 2*1024*1024 {
			return
		}
		data, err := os.ReadFile(path)
		if err != nil || bytes.IndexByte(data, 0) >= 0 {
			return // binary
		}
		for i, line := range strings.Split(string(data), "\n") {
			hit := false
			if re != nil {
				hit = re.MatchString(line)
			} else {
				hit = strings.Contains(strings.ToLower(line), lowerQ)
			}
			if hit {
				snippet := strings.TrimSpace(line)
				if len(snippet) > 200 {
					snippet = snippet[:200]
				}
				matches = append(matches, map[string]any{
					"path": path, "line": i + 1, "text": snippet})
				if len(matches) >= 100 {
					return
				}
			}
		}
	}
	if !info.IsDir() {
		scan(root)
	} else {
		filepath.WalkDir(root, func(path string, d os.DirEntry, err error) error {
			if err != nil {
				return nil
			}
			if d.IsDir() && strings.HasPrefix(d.Name(), ".") && path != root {
				return filepath.SkipDir
			}
			if !d.IsDir() {
				scan(path)
			}
			if len(matches) >= 100 {
				return filepath.SkipAll
			}
			return nil
		})
	}
	return map[string]any{"query": query, "target": root, "tier": "T0",
		"matches": matches, "count": len(matches)}, nil
}

func batchRename(params map[string]any) (map[string]any, error) {
	dir, err := HomeJailed(strParam(params, "dir"))
	if err != nil {
		return nil, err
	}
	find := strParam(params, "find")
	if find == "" {
		return nil, fmt.Errorf("batch_rename needs a non-empty find string")
	}
	replace := strParam(params, "replace")
	entries, err := os.ReadDir(dir)
	if err != nil {
		return nil, err
	}
	type plan struct{ from, to string }
	var plans []plan
	for _, e := range entries {
		if strings.Contains(e.Name(), find) {
			newName := strings.ReplaceAll(e.Name(), find, replace)
			if newName != e.Name() && newName != "" &&
				!strings.ContainsRune(newName, filepath.Separator) {
				plans = append(plans, plan{e.Name(), newName})
			}
		}
	}
	if !boolParam(params, "confirmed") {
		preview := []string{}
		for i, p := range plans {
			if i >= 10 {
				preview = append(preview, "...")
				break
			}
			preview = append(preview, p.from+" -> "+p.to)
		}
		return nil, fmt.Errorf("needs_confirmation: batch_rename would rename %d files in %s (%s); pass confirmed=true",
			len(plans), dir, strings.Join(preview, ", "))
	}
	renamed := []map[string]any{}
	for _, p := range plans {
		dst := filepath.Join(dir, p.to)
		if _, err := os.Stat(dst); err == nil {
			return nil, fmt.Errorf("batch_rename: destination %s already exists, stopped (%d renamed so far)", dst, len(renamed))
		}
		if err := os.Rename(filepath.Join(dir, p.from), dst); err != nil {
			return nil, err
		}
		renamed = append(renamed, map[string]any{"from": p.from, "to": p.to})
	}
	return map[string]any{"dir": dir, "target": dir, "tier": "T1",
		"renamed": renamed, "count": len(renamed)}, nil
}

// fileRestore restores a trashed file/dir to its original location.
// Accepts {trash_path} (exact entry from file_delete result) or
// {path} (original path; latest matching trash entry is used).
// Optional {dst} overrides destination. Existing destination needs
// confirmed=true (backup kept). Never permanent-deletes anything.
func fileRestore(params map[string]any) (map[string]any, error) {
	dir, err := trashDir()
	if err != nil {
		return nil, err
	}
	var trashPath, original string
	if tp := strParam(params, "trash_path"); tp != "" {
		jailed, err := HomeJailed(tp)
		if err != nil {
			return nil, err
		}
		if !strings.HasPrefix(jailed, dir+string(filepath.Separator)) {
			return nil, fmt.Errorf("file_restore: trash_path must be inside the trash dir %s", dir)
		}
		trashPath = jailed
		if data, err := os.ReadFile(trashPath + ".itachi-meta.json"); err == nil {
			var meta map[string]any
			if json.Unmarshal(data, &meta) == nil {
				original, _ = meta["original_path"].(string)
			}
		}
	} else if p := strParam(params, "path"); p != "" {
		jailed, err := HomeJailed(p)
		if err != nil {
			return nil, err
		}
		original = jailed
		entries, err := os.ReadDir(dir)
		if err != nil {
			return nil, err
		}
		// Latest entry whose metadata points at the original path;
		// fall back to latest entry with matching base name.
		var fallback string
		for _, e := range entries {
			if strings.HasSuffix(e.Name(), ".itachi-meta.json") {
				continue
			}
			candidate := filepath.Join(dir, e.Name())
			if data, err := os.ReadFile(candidate + ".itachi-meta.json"); err == nil {
				var meta map[string]any
				if json.Unmarshal(data, &meta) == nil && meta["original_path"] == original {
					if trashPath == "" || e.Name() > filepath.Base(trashPath) {
						trashPath = candidate
					}
					continue
				}
			}
			if strings.HasSuffix(e.Name(), "-"+filepath.Base(original)) {
				if fallback == "" || e.Name() > filepath.Base(fallback) {
					fallback = candidate
				}
			}
		}
		if trashPath == "" {
			trashPath = fallback
		}
		if trashPath == "" {
			return nil, fmt.Errorf("file_restore: no trash entry found for %s", original)
		}
	} else {
		return nil, fmt.Errorf("file_restore needs trash_path or path (original path)")
	}
	if _, err := os.Stat(trashPath); err != nil {
		return nil, fmt.Errorf("file_restore: trash entry missing: %w", err)
	}
	dst := original
	if d := strParam(params, "dst"); d != "" {
		jailed, err := HomeJailed(d)
		if err != nil {
			return nil, err
		}
		dst = jailed
	}
	if dst == "" {
		return nil, fmt.Errorf("file_restore: original path unknown (no metadata); pass dst explicitly")
	}
	res := map[string]any{"trash_path": trashPath, "restored_to": dst,
		"target": dst, "tier": "T1", "restored": true}
	if _, err := os.Stat(dst); err == nil {
		if !boolParam(params, "confirmed") {
			return nil, fmt.Errorf("needs_confirmation: restore destination %s exists; pass confirmed=true (backup kept)", dst)
		}
		backup, err := backupCopy(dst)
		if err != nil {
			return nil, err
		}
		res["backup"] = backup
		if err := os.RemoveAll(dst); err != nil {
			return nil, err
		}
	}
	if err := moveAny(trashPath, dst); err != nil {
		return nil, err
	}
	_ = os.Remove(trashPath + ".itachi-meta.json")
	return res, nil
}
