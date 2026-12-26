# DrCode Shorts Studio 🎬

صانع فيديوهات قصيرة عمودية (YouTube Shorts / Reels / TikTok) يعمل محليًا
على جهازك من صفحة ويب: اكتب السكربت، اختر الصوت والخلفية، واحصل على
فيديو 1080×1920 بصوت عربي وترجمة متزامنة على الشاشة.

**يعمل من غير أي مفاتيح API**: صوت عربي مجاني (Edge TTS بأصوات مصرية
وسعودية وإماراتية، وبديل Piper محلي يعمل دون إنترنت بعد تنزيل صوته مرة
واحدة 61MB إن تعذّر Edge)، خلفيات ملوّنة مولّدة، وترجمة متزامنة.

## التشغيل السريع 🚀

المتطلب الوحيد: [Python 3.10+](https://www.python.org/downloads/)
(على ويندوز فعّل خيار "Add python.exe to PATH" أثناء التثبيت).

1. نزّل المشروع وفك ضغطه (أو `git clone`).
2. شغّل ملف البدء حسب جهازك:
   - **ويندوز**: دبل كليك على `start.bat`
   - **ماك**: دبل كليك على `start.command`
   - **لينكس**: `./start.sh`
   - أو من الطرفية: `python run.py`
3. أول مرة فقط: تُثبّت المتطلبات تلقائيًا داخل المشروع، ويُجهّز FFmpeg
   إن لم يكن موجودًا، ثم تفتح صفحة الويب في متصفحك على
   `http://127.0.0.1:8770`.

لفتح الأداة من موبايلك على نفس الواي فاي: `python run.py --lan`

> صوت Edge TTS يحتاج إنترنت؛ إن تعذّر، يتحول تلقائيًا لصوت Piper المحلي.
> صفحة الويب نفسها تعمل دون إنترنت.

## إضافات اختيارية بمفاتيح API

كلها اختيارية، وتُضبط كمتغيرات بيئة أو في ملف `.env` (انظر `.env.example`).
لا ترفع مفاتيحك إلى GitHub أبدًا.

| المتغير | الفايدة |
|---|---|
| `GEMINI_API_KEY` | توليد السكربت تلقائيًا من موضوع |
| `PEXELS_API_KEY` | صور خلفية حقيقية بدل الخلفيات المولّدة |
| `MASRYVOX_API_KEY` | صوت MasryVox بدل Edge TTS |
| `N8N_WEBHOOK_URL` | توليد السكربت عبر n8n بدل Gemini |

رفع YouTube اختياري أيضًا: ثبّت `requirements-youtube.txt` وضع
`credentials.json` من Google Cloud، ثم استخدم
`python/modules/youtube_uploader.py` من الكود.

## سطر الأوامر

```bash
cd python
python main.py status
python main.py make --title "عنواني" --script "نص الفيديو هنا..." --theme sunset
python main.py make --topic "موضوع"   # يحتاج GEMINI_API_KEY
python main.py web
```

## البنية

- `run.py` + `start.*` — مشغّل نقرة واحدة
- `python/webapp.py` + `python/web/` — لوحة الويب المحلية
- `python/modules/` — المحرك: صوت، سكربت، صور، تركيب فيديو بـ ffmpeg
- `index.html` + `css/` + `js/` — موقع توثيق المشروع
  (`js/codes.js` يُولّد من ملفات بايثون عبر `scripts/build_codes_js.py`)
- `tests/` — اختبارات: `python -m unittest discover -s tests`

## ملحوظات صريحة

- Edge TTS خدمة مجانية من مايكروسوفت؛ جودة الصوت ممتازة لكنها ليست
  مصرية اللهجة بالكامل (أصوات ar-EG فصحى بلكنة مصرية خفيفة).
- الفيديوهات المنتجة تُحفظ في مجلد `output/`.

رخصة MIT — انظر `LICENSE`. خط Cairo برخصة OFL.
