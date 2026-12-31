**[Download Dawwer.exe for Windows x64](https://github.com/mohammadabulebda00/dawwer/releases/download/v0.4.0/Dawwer.exe)** · [SHA-256](https://github.com/mohammadabulebda00/dawwer/releases/download/v0.4.0/SHA256SUMS.txt)

Close any running copy, then replace the old EXE. No Python installation is needed. This build is unsigned.

## What's new

Select a result and press Ctrl+P to preview indexed text. Search now handles numeric and named Excel sheets together. Folder monitoring, more precise timestamps and retries keep the index current. OCR stays within the requested scan. Windows OCR resources are released before the window closes to prevent a shutdown crash.

Allow time for one index refresh after upgrading. Press F5 for an immediate refresh. Scanned pages need the corresponding Windows OCR language.

## ما الجديد

حدّد نتيجة واضغط Ctrl+P لمعاينة النص المفهرس. أُصلح البحث في ملفات Excel التي تجمع بين أسماء أوراق رقمية ونصية. يراقب دوّر المجلدات ويعيد محاولة قراءة الملفات المتعثّرة ويقصر التعرّف الضوئي على نطاق الفحص. عالجنا أيضًا عطلًا عند إغلاق البرنامج مع تفعيل التعرّف الضوئي.

قد يستغرق تحديث الفهرس الأول بعد الترقية بعض الوقت. اضغط F5 للتحديث الفوري. تحتاج الصفحات المصوّرة إلى لغة التعرّف الضوئي المناسبة في Windows.

**التثبيت** أغلق النسخة السابقة ثم استبدل الملف التنفيذي. لا تحتاج إلى تثبيت Python. الملف غير موقّع رقميًا.

## Verification

Tested on Windows using the packaged executable. Arabic window, indexing a temporary document, Arabic spelling normalization, preview and search results.

Compare this PowerShell result with `SHA256SUMS.txt` before running the file.

```powershell
Get-FileHash .\Dawwer.exe -Algorithm SHA256
```

[Source changes](https://github.com/mohammadabulebda00/dawwer/compare/v0.3.0...v0.4.0)

[Code signing policy](https://github.com/mohammadabulebda00/dawwer/blob/main/CODE_SIGNING.md) · [Privacy policy](https://github.com/mohammadabulebda00/dawwer/blob/main/PRIVACY.md)
