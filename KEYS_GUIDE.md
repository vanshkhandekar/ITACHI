# ITACHI — Free API Keys Guide (khud banao, dashboard me dalo)

> **Sabse important rule:** API key kabhi chat me, screenshot me ya kisi ko
> mat bhejna. Key sirf ITACHI dashboard ke andar paste hogi. Dashboard key ko
> encrypted save karta hai aur screen par masked dikhata hai.
>
> Limits neeche 2026-12-24 ki research ke hisaab se hain. Companies limits
> badal sakti hain — signup ke time page par jo dikhe wahi final hai
> (**verify at signup**).

Pehle ye 3 keys banao: **Groq + Gemini** (chat AI, multiple APIs) aur
**Fish Audio** (voice ki ek hi API). OpenRouter optional fallback hai.

> **Status 2026-12-24:** Teeno keys (naam ITACHI) ban chuki hain aur
> live test PASS hain — Groq `openai/gpt-oss-120b`, Gemini
> `gemini-3-flash-preview` (purani `opensky` key delete ho gayi), Fish
> Hindi voice "Narration" free `s3-pro-free` model par (sample:
> `itachi-voice-test.mp3`). Fish ka API balance check nahi ho paya
> (key me `billing:read` scope nahi hai, 403) lekin free model bina
> payment ke chal gaya. Ab bas ye keys laptop ke ITACHI dashboard me
> dalni hain (Model Manager / Voice Studio), phir Self-test / Preview.
>
> ⚠️ **Copy-paste wali galti jo hui thi:** cloud browser me "Copy"
> dabane se key usi browser ke clipboard me jaati hai, tumhare phone ke
> clipboard me **nahi** — paste me purani/adhuri cheez jaati hai aur key
> invalid aati hai. Key hamesha **apne phone/laptop ke browser** me
> khol kar wahi se copy karo, phir turant paste karo, beech me kuch aur
> copy mat karo.

---

## 1. Groq — chat AI (free, card nahi chahiye)

1. Browser me kholo: **https://console.groq.com**
2. Sign up / login karo (email, Google ya GitHub se).
3. Left/top menu me **API Keys** kholo, ya seedha:
   **https://console.groq.com/keys**
4. **Create API Key** dabao, naam rakho `ITACHI`, key copy kar lo.
   Key `gsk_` se shuru hoti hai. **Key sirf ek baar dikhti hai** — usi
   time copy karna, warna nayi banani padegi.
5. ITACHI dashboard kholo → **AI Model Manager** → provider preset
   **Groq** chuno → API key wale box me paste karo → **Add / Save**.
   Model pehle se set hai: `openai/gpt-oss-120b` (tez chahiye to
   `openai/gpt-oss-20b` bhi chalega).
6. **Self-test** button dabao.

**Success matlab:** Self-test me connection + model + streaming teeno green/
pass aur latency (ms) dikhe. Phir AI Chat me kuch likh ke bhejo, jawab aana
chahiye aur status dot 🟢 ho jayega.

**Free limits (2026-12-24 research):** card nahi chahiye. Chat models par
lagbhag **10 requests/minute, 100 requests/day, 8,000 tokens/minute** per
model. Apni asal limits yaha dekho: https://console.groq.com/settings/limits
Purane Llama models free plan se hat chuke hain, isliye ITACHI me
`gpt-oss` model default hai.

## 2. Gemini — chat AI dusri API (free, card nahi chahiye)

> ⚠️ **Purani Gemini key pehle delete karo.** Jo key pehle kabhi chat me
> aa gayi thi, wo unsafe hai. Neeche step 3 me purani key delete karke
> bilkul nayi key banao. Purani key ITACHI me kabhi mat dalna.

1. Browser me kholo: **https://aistudio.google.com/apikey**
2. Apne Google account se sign in karo, terms accept karo.
3. API keys ki list me purani key dikhe to use **delete** kar do.
4. **Create API key** dabao → project chuno (ya naya/default project
   banne do) → nayi key copy kar lo.
5. ITACHI dashboard → **AI Model Manager** → provider preset
   **Google Gemini** chuno → key paste karo → **Add / Save**.
   Model pehle se set hai: `gemini-3-flash-preview` — ye model
   2026-12-24 ko nayi key par live test me chala tha (200, ~2.7s).
   Dhyaan do: purana `gemini-2.5-flash` naye users ke liye band hai,
   us par **404 "no longer available to new users"** aata hai — wo mat
   dalna. `gemini-flash-latest` par kabhi-kabhi zyada bheed me **503**
   aa sakta hai; aisa ho to thoda ruk kar dobara try karo ya Groq
   fallback use karo (isiliye dono APIs rakhi hain).
6. **Self-test** button dabao.

**Success matlab:** Self-test pass + latency dikhe, chat me jawab aaye,
status dot 🟢.

**Free limits (2026-12-24 research):** card nahi chahiye. Flash /
Flash-Lite models free tier me hain; Pro/Carbon/Neon jaise bade models
paid hain — unhe mat chunna. Limits per-project hoti hain aur AI Studio
ke Dashboard → Rate limit page par dikhti hain. Ek dhyaan wali baat:
free tier par Google tumhare prompts ko product improve karne me use kar
sakta hai, isliye bahut private cheezein free Gemini ko mat bhejna.
Nayi key ko active hone me kabhi-kabhi 1 minute lagta hai — turant 401
aaye to 1 minute ruk kar phir Self-test dabao.

## 3. Fish Audio — voice ki EK HI API

Voice ke liye sirf Fish Audio hai. Koi dusri voice API nahi dalni.
Alag-alag awaazein Fish ke andar hi profiles se hongi, ek hi key se.

1. Browser me kholo: **https://fish.audio** → sign up karo, email verify karo.
2. Developers / Get Started page kholo:
   **https://fish.audio/app/developers/get-started/**
3. **Get your API key** dabao → key copy kar lo (key ek hi baar dikhti hai).
   Baad me keys yaha milti hain: https://fish.audio/app/api-keys
4. ITACHI dashboard → **Voice Studio** → **Fish Audio API key** wale box
   me key paste karo. Model `s3-pro-free` chuno (free testing ke liye;
   `s3-pro` paid hai, uske liye API credit chahiye hota hai).
5. Profile save karo, phir **Test connection** dabao — ye credit/status
   dikhayega.
6. **Awaaz (voice) chunna:** profile ke **Voices** button se available
   voices ki list aayegi. **Default voice: "neel"**
   (`reference_id` `6209a5682085409fa935f901f0bce950`) — user ne
   2026-12-25 ko samples sun ke chuna, Voice Studio me pehle se bhara
   milega. Badalna ho to Voices list se dusri voice chun lo.
   Dhyaan do: **Test connection** ka credit/balance check 403 de sakta
   hai agar key me `billing:read` scope na ho — iska matlab key galat
   nahi hai, balance bas dikh nahi raha; Preview chale to sab theek hai.
   Hindi ke liye:
   - List me Hindi / Indian accent wali voice dhundho.
   - Jo voice pasand aaye, uska `reference_id` profile ke
     **FISH VOICE REFERENCE_ID** box me dalo.
   - Language **Hindi** rakho (Hinglish ke liye bhi Hindi hi best rehta hai),
     speed `1` se shuru karo.
   - Emotion chahiye to text me `[happy]`, `[calm]` jaise bracket tags
     likh sakte ho — Fish yahi support karta hai. Pitch/stability Fish
     API me hai hi nahi, isliye ITACHI me wo sliders nahi hain.
7. **Preview (real synthesis)** dabao — "Hello, I am ITACHI..." wali line
   Fish ki awaaz me sunai deni chahiye. Pasand aaye to profile ko
   **Make default** kar do.

**Success matlab:** Test connection pass, Preview me asal Fish awaaz
sunai de, Voice Studio ka status 🟢. Agar key na ho ya Fish fail ho jaye
to browser voice automatic fallback hai — wo koi dusri API nahi hai.

**Free/paid sach (2026-12-24 research):** Fish ki website ka Free plan
(8,000 credits/month) aur API ka paisa **alag-alag** hai — website plan
API ko pay nahi karta. API me `s3-pro-free` model free testing ke liye
hai (koi speed/uptime guarantee nahi). `s3-pro` paid hai, lagbhag
$15 per 10 lakh UTF-8 bytes. Pehle `s3-pro-free` se test karo, paisa
tabhi dalna jab tum khud decide karo. Card signup par nahi chahiye;
paid model use karne par credit top-up lagega.

## 4. OpenRouter — optional fallback (free models)

Ye zaroori nahi hai. Groq + Gemini ke baad teesri backup API chahiye ho
tabhi banao.

1. **https://openrouter.ai** par sign up karo (card nahi chahiye).
2. **https://openrouter.ai/settings/keys** kholo → **New Key** → copy karo.
   Key `sk-or-` se shuru hoti hai.
3. ITACHI → **AI Model Manager** → preset **OpenRouter** → key paste karo.
4. Model ID me koi `:free` wala model dalo, jaise list me jo us time free
   ho, ya `openrouter/free` (ye khud koi free model chun leta hai).
   Free models ki list badalti rehti hai — openrouter.ai/models par
   price filter FREE karke dekho.
5. **Self-test** dabao. Fallback order me ise Groq/Gemini ke **baad** rakho.

**Free limits (2026-12-24 research):** `:free` models par
**20 requests/minute, 50 requests/day**. $10 credit kharidne par daily
limit 1,000 ho jati hai — abhi kharidne ki zaroorat nahi hai.

---

## Errors ka matlab (ghabrana mat)

| Error | Matlab | Kya karo |
|---|---|---|
| **401 / 403** | Key galat hai, delete ho chuki hai, ya abhi active nahi hui | Key dobara copy karke paste karo (aage-peeche space na ho). Gemini nayi key ho to 1 minute ruko. Phir bhi aaye to nayi key banao |
| **429** | Free limit khatm (minute ya din ki) | Thoda ruko, ya dusri API use karo — isiliye Groq + Gemini dono rakhe hain, ITACHI khud fallback karega |
| **402** (Fish) | Paid model chuna hai aur API credit nahi hai | Fish model `s3-pro-free` kar do |
| **404 / model not found** | Model ID galat ya free plan se hat gaya | Preset ka default model wapas rakho, ya provider ki site par current model ID dekho |
| **Timeout** | Internet slow ya provider busy | Dobara Self-test dabao; baar-baar ho to dusri API primary rakho |

## Order yaad rakho

1. Groq key → Self-test 🟢
2. Purani Gemini key delete → nayi Gemini key → Self-test 🟢
3. Fish key → Test connection → Voices → Hindi voice → Preview suno → Make default
4. (Optional) OpenRouter `:free` fallback

Teeno ho jayein to ITACHI chat + voice dono live ho jayenge.


## Fish Audio key scopes (0.5.8)

Create/edit the Fish key on **fish.audio** API Keys (keys made on fish.ai cannot use speech). Enable **Text to Speech (`tts:write`)** for preview/speaking and **Voice Models read (`models:read`)** for listing voices, or use a Classic key. `billing:read` is optional — ITACHI self-test does not depend on it. A 403 `insufficient_scope` means the key is valid but missing a permission; ITACHI now says exactly which one.
