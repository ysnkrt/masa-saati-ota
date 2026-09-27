import gc
import os

try:
    import machine
except Exception:
    machine = None

_OTA_PENDING = "ota_pending.txt"
_OTA_BOOTING = "ota_booting.txt"
_OTA_FILES = (
    "main.py", "clock_app.mpy", "gpt_stream.py", "sor_feature.py",
    "ses_feature.py", "ota_feature.py", "ota_release.txt", "ca_roots.der",
    "gpt_stream.mpy", "sor_feature.mpy", "ses_feature.mpy",
)
# Onceden derlenmis gelen moduller. Ayni adla .py de varsa .mpy'yi
# golgeler (MicroPython once .py'ye bakar) ve cihaz her acilista 90 KB'tan
# fazla gecici bellekle derlemeye calisir -- GPT ekrani bu yuzden
# "GPT HATASI" veriyordu.
_MPY_MODULLER = ("gpt_stream", "sor_feature", "ses_feature")

# Acilis hata sayaci. clock_app bir sure sorunsuz calisinca siliniyor;
# sinira gelirse uygulama hic baslatilmaz -- REPL acik kalir, USB'den
# mudahale edilir.
#
# SAYAC NE ZAMAN ARTAR: yalnizca onceki calisma KENDILIGINDEN bitmisse.
# Yani watchdog resetinden sonra (kod kilitlendi) veya clock_app istisna
# atarsa. Eskiden her acilista artiyordu ve bu YANLIS ALARM uretiyordu:
# saat tam acilip ana dongude 5 saniye durana kadar ~31 saniye geciyor,
# bu sure dolmadan cihazi uc kez kapatip acmak -- ki masa saatinde son
# derece dogal -- guvenli modu tetikliyordu. Ekran siyah kaliyor,
# uygulama hic baslamiyordu. Fisi cekmek bir kod hatasi degildir.
#
# reset_cause() RP2'de machine.reset()'i de watchdog olarak raporlar,
# yani WDT ile yazilimsal reset ayrilamaz; ama GUC ACILISI (PWRON)
# ayrilabilir ve tek gereken de o.
_BOOT_FAIL_FILE = "acilis_hata.txt"
_BOOT_FAIL_LIMIT = 3
_PWRON_RESET = 1


def _exists(path):
    try:
        os.stat(path)
        return True
    except Exception:
        return False


def _remove(path):
    try:
        os.remove(path)
    except Exception:
        pass


def _boot_fail_count():
    try:
        f = open(_BOOT_FAIL_FILE)
        value = f.read().strip()
        f.close()
        return int(value)
    except Exception:
        return 0


def _boot_fail_bump(count):
    try:
        f = open(_BOOT_FAIL_FILE, "w")
        f.write(str(count))
        f.close()
    except Exception:
        pass


def _restore_ota_backup():
    restored = False
    for name in _OTA_FILES:
        backup = ".bak_" + name
        if _exists(backup):
            _remove(name)
            try:
                os.rename(backup, name)
                restored = True
            except Exception:
                pass
        _remove(".ota_" + name)
    _remove(_OTA_PENDING)
    _remove(_OTA_BOOTING)
    return restored


def _prepare_ota_boot():
    if not _exists(_OTA_PENDING):
        return False
    if _exists(_OTA_BOOTING):
        _restore_ota_backup()
        return False
    try:
        f = open(_OTA_BOOTING, "w")
        f.write("1")
        f.close()
        return True
    except Exception:
        _restore_ota_backup()
        return False


gc.collect()

_fails = _boot_fail_count()
if _fails >= _BOOT_FAIL_LIMIT:
    # Guvenli mod: uygulamayi hic baslatma. Bir OTA denemesi yarim
    # kaldiysa once onu geri al, sonra REPL'e dus.
    if _exists(_OTA_PENDING) or _exists(_OTA_BOOTING):
        _restore_ota_backup()
    print()
    print("=" * 46)
    print(" GUVENLI MOD - acilis %d kez basarisiz oldu." % _fails)
    print(" Uygulama baslatilmadi, REPL kullanilabilir.")
    print(" Hata kayitlari: hatalar.txt / last_error.txt")
    print(" Normale donmek icin: os.remove('%s')" % _BOOT_FAIL_FILE)
    print("=" * 46)
else:
    _guc_acilisi = False
    if machine is not None:
        try:
            _guc_acilisi = (machine.reset_cause() ==
                            getattr(machine, "PWRON_RESET", _PWRON_RESET))
        except Exception:
            _guc_acilisi = False
    if not _guc_acilisi:
        _boot_fail_bump(_fails + 1)
    _ota_trial_boot = _prepare_ota_boot()

    try:
        # clock_app onceden derlenmis .mpy olarak geliyor; cihazda
        # derleyici yok. clock_app.py bulunursa .mpy'yi golgeler ve saat
        # hic acilmaz, bu yuzden siliniyor.
        try:
            os.stat("clock_app.mpy")
            try:
                os.stat("clock_app.py")
                os.remove("clock_app.py")
            except Exception:
                pass
        except Exception:
            pass
        # .mpy geldiyse eski .py kaldirilir. OTA deneme acilisinda silinmez,
        # yedege alinir: acilis basarisiz olursa _restore_ota_backup onu
        # geri koyar ve eski surum eski .py ile calisir.
        for _name in _MPY_MODULLER:
            if _exists(_name + ".mpy") and _exists(_name + ".py"):
                if _ota_trial_boot:
                    _remove(".bak_" + _name + ".py")
                    try:
                        os.rename(_name + ".py", ".bak_" + _name + ".py")
                    except Exception:
                        _remove(_name + ".py")
                else:
                    _remove(_name + ".py")
        # ota_feature hala .py; eski bir .mpy kalmissa onu golgelemesin.
        if _exists("ota_feature.py"):
            _remove("ota_feature.mpy")
        import clock_app
        clock_app.run_clock()
    except KeyboardInterrupt:
        raise
    except Exception as exc:
        _boot_fail_bump(_boot_fail_count() + 1)
        try:
            f = open("last_error.txt", "w")
            f.write(repr(exc) + "\n")
            f.close()
        except Exception:
            pass
        if _ota_trial_boot:
            _restore_ota_backup()
            if machine is not None:
                try:
                    machine.reset()
                except Exception:
                    pass
        raise
