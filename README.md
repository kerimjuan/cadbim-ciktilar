# CADBİM Dönüşüm Çıktıları Dashboard'u

Claude Code ile yürütülen dönüşüm projelerinin çıktı sayılarını gösteren statik sayfa (GitHub Pages).

- `config.json`: projeler ve sayaçlar. Yeni proje (ör. video üretimi) eklemek için bir proje bloğu ekleyin:
  `{"id":"video","name":"Video Üretimi","root":"C:\\...\\Videolar","counters":[{"id":"mp4","label":"Video","type":"files","path":"","patterns":["*.mp4"]}]}`
  - `type: files`: `path` altında `patterns` ile eşleşen dosyaları sayar (`exclude` klasör/dosya adı kalıpları).
  - `type: json_jobs`: log JSON'larında `field == value` olan benzersiz işleri sayar.
  - `subprojects` verilirse `{sub}` her alt klasör için yerine konur.
- `collect.py`: kaynak klasörleri yalnızca okur, `docs/data.json` dosyasını yazar. Geçmiş, bugün diskte olan
  çıktıların ilk oluşma tarihinden kurulur; silinen dosyalar geçmişte görünmez.
- `publish.ps1`: sayıları yeniden hesaplar, değişiklik varsa commit edip push eder.
