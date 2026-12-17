# Async JSON Chat

Aynı bilgisayarda birden fazla terminalden katılabileceğiniz bir grup sohbeti.
Python ile yazılan sunucu, bir kullanıcının mesajını o sırada odada bulunan diğer
kullanıcılara iletir. Biri odaya girdiğinde veya odadan ayrıldığında herkese haber verir.

```text
Kullanıcı adınız: Ada
[SİSTEM] Hoş geldin Ada!
[SİSTEM] Can sohbete katıldı!
> Selam Can, nasılsın? 👋
[Can]: İyiyim, teşekkürler.
[SİSTEM] Can sohbetten ayrıldı.
> /exit
Sohbet kapatıldı.
```

## Yerel kullanım

**Python 3.11 veya üzeri** gerekir. Tek harici bağımlılık, terminalden eşzamansız
girdi almak için kullanılan `aioconsole` paketidir.

macOS veya Linux üzerinde proje klasöründe aşağıdaki komutları çalıştırın.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
.venv/bin/python server.py
```

Sunucuyu açık bırakın. Aynı klasörde iki yeni terminal açın ve her birinde
aşağıdaki komutu çalıştırın. Farklı kullanıcı adları seçin.

```sh
.venv/bin/python client.py
```

Windows üzerinde sanal ortamı `py -m venv .venv` ile oluşturun. Diğer komutlarda
`.venv/bin/python` yerine `.venv\Scripts\python.exe` kullanın.

Mesaj göndermek için **Enter**, sohbetten ayrılmak için **`/exit`** kullanın.
Sunucuyu kendi terminalinde **Ctrl+C** ile durdurabilirsiniz.

## Mesajlar nasıl iletilir?

- [server.py](server.py) tek bir `asyncio` olay döngüsünde TCP bağlantılarını yönetir.
  Bağlı kullanıcıları bellekte tutar ve mesajları gönderen dışındaki katılımcılara dağıtır.
- [client.py](client.py) bir `TaskGroup` içinde klavyeyi ve sunucuyu aynı anda dinler.
  Bağlantı kapanırsa klavyede giriş bekleyen görevi de durdurur.
- [protocol.py](protocol.py) her JSON nesnesini UTF-8 ile kodlar ve sonuna bir satır
  sonu karakteri ekler. Böylece TCP akışında bir mesajın nerede bittiği bellidir.

| Yön | Örnek JSON |
| --- | --- |
| Ada → Sunucu | `{"type":"join","username":"Ada"}` |
| Ada → Sunucu | `{"type":"message","message":"Selam!"}` |
| Sunucu → Diğer katılımcılar | `{"type":"message","sender":"Ada","message":"Selam!"}` |

Sunucu, bildirimleri `system`, hataları `error` türüyle iletir.

## Güvenlik ve sınırlar

Bu proje yerel ağ programlama alıştırmasıdır. Sunucu yalnızca
`127.0.0.1:8888` adresini dinler. Kullanıcı adları oturum boyunca ayrılır.
Kimlik doğrulama ve TLS şifrelemesi yoktur. Sunucuyu internete açmayın ve
hassas bilgi göndermeyin.

- Sunucu, gönderen adını bağlantıdan belirler. Aynı bağlantı ikinci bir ad alamaz.
- Kullanıcı adları en fazla 32, mesajlar en fazla 2.000 karakterdir. Kontrol
  karakterleri reddedilir. JSON satırının üst sınırı 8 KiB'dir.
- İlk katılım paketi için 15 saniye beklenir. Sunucu, bağlanan ve ayrılan
  kullanıcı adlarını terminale yazar. Mesaj geçmişini kaydetmez.

## Testler

```sh
.venv/bin/python -m unittest discover -s tests -v
```

Testler geçici bir yerel TCP portu kullanır. Ayrı bir sunucu başlatmanız gerekmez.
