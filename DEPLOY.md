# گذاشتن روی سرور رایگان Render

فایل‌های لازم آماده است: `requirements.txt`، `render.yaml`، `.gitignore`.

## ۱. کد را در GitHub بگذارید

حساب GitHub بسازید و یک مخزن خالی (Private هم می‌شود) با نام `gold-news` بسازید. بعد در Git Bash:

```bash
cd /d/Works/gold-news
git init
git add .
git commit -m "Gold and silver news desk"
git branch -M main
git remote add origin https://github.com/USER/gold-news.git
git push -u origin main
```

`USER` را با نام کاربری خود عوض کنید. فایل `data/news.db` و پوشه `.venv` با `.gitignore` بیرون می‌مانند.

## ۲. در Render بسازید

1. به https://dashboard.render.com بروید و با GitHub وارد شوید.
2. `New` ← `Blueprint`.
3. مخزن `gold-news` را انتخاب کنید. Render فایل `render.yaml` را می‌خواند.
4. کلیدهای تلگرام را اگر می‌خواهید وارد کنید (اختیاری): `TELEGRAM_BOT_TOKEN` و `TELEGRAM_CHAT_ID`.
5. `Apply` را بزنید. ساخت و انتشار چند دقیقه طول می‌کشد.

آدرس نهایی چیزی مثل `https://gold-news-desk.onrender.com` است.

## ۳. بیدار نگه داشتن

سرور رایگان پس از ۱۵ دقیقه بی‌کاری می‌خوابد. با یک پینگ رایگان هر ۱۰ دقیقه بیدار می‌ماند:

1. در https://cron-job.org حساب بسازید.
2. یک کار بسازید: آدرس `https://gold-news-desk.onrender.com/api/health`، هر ۱۰ دقیقه.
3. یا همین کار را در https://uptimerobot.com با بازه ۵ دقیقه انجام دهید.

مصرف: ۷۴۴ ساعت در ماه، سقف رایگان ۷۵۰ ساعت است.

## ۴. به‌روزرسانی خودکار

- خبر: صفحه هر ۵ دقیقه خودش از سرور خبر تازه می‌گیرد.
- کد: با هر `git push`، Render خودش دوباره منتشر می‌کند.

## محدودیت‌ها

- اولین بازدید بعد از خواب حدود یک دقیقه طول می‌کشد.
- فایل SQLite آرشیو با هر ری‌استارت پاک می‌شود. خبر‌ها و تقویم دوباره گرفته می‌شوند، پس نمایش لطمه نمی‌خورد.
- پهنای باند رایگان ۵ گیگابایت در ماه است. برای یک تیم کوچک کافی است.
