"""LoRA / QLoRA ince ayari (GPU'lu ortamda, or. Google Colab'de calisir).

Kullanim:
  python scripts/egit_colab.py            # tam egitim
  python scripts/egit_colab.py --deneme   # zinciri sinamak icin 24 ornekle kisa egitim

Cikti: finetune/adapter/ (adapter_model.safetensors + adapter_config.json) ve finetune/egitim_kaydi.json
"""
from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import math
import sys
import time
from pathlib import Path

import os

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))
# Bellek parcalanmasini azaltir (kucuk kartlarda bellek tasmasina karsi); torch yuklenmeden once ayarlanmalidir.
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

import torch  # noqa: E402
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, Trainer, TrainingArguments  # noqa: E402

from econllm.model.sohbet_sablonu import asistan_govdesi, istem_olustur  # noqa: E402

FT = KOK / "finetune"
# Hizli mod kotalari (toplam 1000): aciklama ve arac secimi ornekleri oncelikli, kolay kalite ornekleri az.
HIZLI_KOTALAR = {"veri_ve_kalite": 120, "analiz": 400, "backtest": 135, "aciklama": 345}


class OrnekKumesi(torch.utils.data.Dataset):
    """JSONL orneklerini (istem -> asistan yaniti) token dizilerine cevirir; kayip yalniz yanitta hesaplanir."""

    def __init__(self, yol: Path, belirtecleyici, arac_tanimlari: dict, azami_token: int, sinir: int | None = None,
                 kotalar: dict[str, int] | None = None) -> None:
        self.ogeler: list[dict] = []
        self.atlanan = 0
        with yol.open(encoding="utf-8") as dosya:
            satirlar = [json.loads(satir) for satir in dosya]
        if kotalar:
            # Hizli mod: her asamadan belirli sayida ornek (dosya zaten sabit tohumla karistirilmis oldugu icin ilk N).
            kalan = dict(kotalar)
            secilen = []
            for ornek in satirlar:
                if kalan.get(ornek["asama"], 0) > 0:
                    kalan[ornek["asama"]] -= 1
                    secilen.append(ornek)
            satirlar = secilen
        for ornek in satirlar:
            araclar = [arac_tanimlari[ad] for ad in ornek["araclar"]] or None
            istem = istem_olustur(ornek["messages"][:-1], araclar)
            hedef = asistan_govdesi(ornek["messages"][-1]).rstrip("\n")
            istem_idleri = belirtecleyici(istem, add_special_tokens=False)["input_ids"]
            hedef_idleri = belirtecleyici(hedef, add_special_tokens=False)["input_ids"]
            if len(istem_idleri) + len(hedef_idleri) > azami_token:
                self.atlanan += 1
                continue
            self.ogeler.append({"input_ids": istem_idleri + hedef_idleri,
                                "labels": [-100] * len(istem_idleri) + hedef_idleri})
            if sinir and len(self.ogeler) >= sinir:
                break

    def __len__(self) -> int:
        return len(self.ogeler)

    def __getitem__(self, sira: int) -> dict:
        return self.ogeler[sira]


class Doldurucu:
    def __init__(self, dolgu_idsi: int) -> None:
        self.dolgu = dolgu_idsi

    def __call__(self, yigin: list[dict]) -> dict:
        uzunluk = max(len(o["input_ids"]) for o in yigin)
        girdi = [o["input_ids"] + [self.dolgu] * (uzunluk - len(o["input_ids"])) for o in yigin]
        etiket = [o["labels"] + [-100] * (uzunluk - len(o["labels"])) for o in yigin]
        maske = [[1] * len(o["input_ids"]) + [0] * (uzunluk - len(o["input_ids"])) for o in yigin]
        return {"input_ids": torch.tensor(girdi), "labels": torch.tensor(etiket), "attention_mask": torch.tensor(maske)}


class YanitKaybiEgitici(Trainer):
    """Kaybi yalnizca asistan yanitinin konumlarinda hesaplar.

    Standart yol tum dizinin her konumu icin sozluk boyutunda (yaklasik 150 bin) skor uretir; uzun istemlerde bu
    tek basina birkac GB bellek ister ve kucuk kartlarda bellek tasmasina yol acar. Burada govde bir kez calisir,
    cikis katmani yalnizca etiketli (yanit) konumlara uygulanir. Sonuc matematiksel olarak aynidir.
    """

    def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
        etiketler = inputs["labels"]
        temel = model.get_base_model() if hasattr(model, "get_base_model") else model
        govde = getattr(temel, temel.base_model_prefix)
        gizli = govde(input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"]).last_hidden_state
        hedefler = etiketler[:, 1:]
        secim = hedefler != -100
        skorlar = temel.get_output_embeddings()(gizli[:, :-1][secim])
        kayip = torch.nn.functional.cross_entropy(skorlar.float(), hedefler[secim])
        return (kayip, {"loss": kayip}) if return_outputs else kayip


def main() -> int:
    ayrac = argparse.ArgumentParser()
    ayrac.add_argument("--deneme", action="store_true")
    ayrac.add_argument("--hizli", action="store_true", help="Kucuk kartlar icin: asama kotali 1000 ornek, tek tur")
    secenek = ayrac.parse_args()
    ayar = json.loads((FT / "ayarlar.json").read_text(encoding="utf-8"))
    e = ayar["egitim"]
    yerel_mac = not torch.cuda.is_available() and torch.backends.mps.is_available()
    if yerel_mac:
        # Yedek yol: Apple Silicon (MPS). 4-bit nicemleme ve karma duyarlik yok; model fp16 yuklenir, LoRA ayni kalir.
        import os
        bellek_gb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
        gpu, dort_bit, yigin, bf16, hesap_turu, aygit = "Apple Silicon (MPS)", False, 1, False, torch.float16, "mps"
    elif torch.cuda.is_available():
        aygit = 0
        bellek_gb = torch.cuda.get_device_properties(0).total_memory / 1024**3
        gpu = torch.cuda.get_device_name(0)
        dort_bit = bellek_gb < 30
        yigin = 1 if bellek_gb < 30 else 4
        # T4 gibi eski kartlar bf16'yi donanimda desteklemez; onlarda fp16 kullanilir.
        try:
            bf16 = bool(torch.cuda.is_bf16_supported(including_emulation=False))
        except TypeError:
            bf16 = "T4" not in gpu and bool(torch.cuda.is_bf16_supported())
        hesap_turu = torch.bfloat16 if bf16 else torch.float16
    else:
        print("HATA: GPU bulunamadi. Colab'de Calisma zamani > Calisma zamani turunu degistir > GPU secin.", file=sys.stderr)
        return 1
    print(f"GPU: {gpu} ({bellek_gb:.0f} GB) | 4-bit: {dort_bit} | yigin: {yigin} | sayi bicimi: {'bf16' if bf16 else 'fp16'}")

    belirtecleyici = AutoTokenizer.from_pretrained(ayar["temel_model"])
    if belirtecleyici.pad_token_id is None:
        belirtecleyici.pad_token = belirtecleyici.eos_token
    nicemleme = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                                   bnb_4bit_compute_dtype=hesap_turu) if dort_bit else None
    model = AutoModelForCausalLM.from_pretrained(ayar["temel_model"], quantization_config=nicemleme,
                                                 torch_dtype=hesap_turu, device_map={"": aygit})
    if dort_bit:
        model = prepare_model_for_kbit_training(model)
    model.gradient_checkpointing_enable()
    model.config.use_cache = False
    model = get_peft_model(model, LoraConfig(task_type="CAUSAL_LM", **ayar["lora"]))
    model.print_trainable_parameters()

    tanimlar = {t["function"]["name"]: t for t in json.loads((FT / "araclar.json").read_text(encoding="utf-8"))}
    kotalar = HIZLI_KOTALAR if secenek.hizli else None
    egitim = OrnekKumesi(FT / "train.jsonl", belirtecleyici, tanimlar, e["azami_token"], 24 if secenek.deneme else None, kotalar)
    dogrulama = OrnekKumesi(FT / "valid.jsonl", belirtecleyici, tanimlar, e["azami_token"],
                            8 if secenek.deneme else 40 if secenek.hizli else None)
    print(f"Egitim ornegi: {len(egitim)} (uzunluk nedeniyle atlanan {egitim.atlanan}) | dogrulama: {len(dogrulama)}")

    epoch = 1 if (secenek.deneme or secenek.hizli) else e["epoch"]
    biriktirme = max(1, e["etkin_yigin_boyutu"] // yigin)
    toplam_adim = max(1, math.ceil(len(egitim) / (yigin * biriktirme)) * epoch)
    istenen = dict(
        output_dir=str(FT / "ara_kayit"), num_train_epochs=epoch,
        per_device_train_batch_size=yigin, per_device_eval_batch_size=yigin, gradient_accumulation_steps=biriktirme,
        learning_rate=e["ogrenme_orani"], lr_scheduler_type=e["zamanlayici"],
        warmup_steps=max(1, int(e["isinma_orani"] * toplam_adim)),
        weight_decay=e["agirlik_azalmasi"], logging_steps=1 if secenek.deneme else 5,
        eval_strategy="epoch", save_strategy="epoch", save_total_limit=1, bf16=bf16, fp16=not bf16 and not yerel_mac,
        seed=e["tohum"],
        group_by_length=True, report_to="none", optim="adamw_torch", prediction_loss_only=True,
    )
    # Kutuphane surumleri arasinda ayar adlari degisebiliyor: desteklenmeyen ayarlar atlanir ve acikca yazdirilir.
    desteklenen = set(inspect.signature(TrainingArguments.__init__).parameters)
    if "eval_strategy" not in desteklenen and "evaluation_strategy" in desteklenen:
        istenen["evaluation_strategy"] = istenen.pop("eval_strategy")
    atlanan = sorted(set(istenen) - desteklenen)
    if atlanan:
        print(f"UYARI: bu transformers surumu su ayarlari desteklemiyor, atlandi: {atlanan}")
    argumanlar = TrainingArguments(**{k: v for k, v in istenen.items() if k in desteklenen})
    egitici = YanitKaybiEgitici(model=model, args=argumanlar, train_dataset=egitim, eval_dataset=dogrulama,
                      data_collator=Doldurucu(belirtecleyici.pad_token_id))
    # On ucus: en uzun ornekle bir ileri-geri gecis. Bellek yetmeyecekse saatler sonra degil simdi anlasilir.
    en_uzun = max(egitim.ogeler, key=lambda o: len(o["input_ids"]))
    print(f"Bellek testi: en uzun ornek {len(en_uzun['input_ids'])} token...")
    model.train()  # bellek tasarrufu (gradient checkpointing) yalniz egitim kipinde etkindir; test de ayni kipte yapilir
    try:
        yigin_ornegi = {k: v.to(model.device) for k, v in Doldurucu(belirtecleyici.pad_token_id)([en_uzun]).items()}
        with torch.autocast(device_type="cuda", dtype=hesap_turu, enabled=not yerel_mac):
            test_kaybi = egitici.compute_loss(model, yigin_ornegi)
        test_kaybi.backward()
        model.zero_grad(set_to_none=True)
        del yigin_ornegi, test_kaybi
    except torch.OutOfMemoryError:
        print("HATA: en uzun ornek bu ekran kartinin bellegine sigmiyor. finetune/ayarlar.json icindeki 'azami_token' "
              "degeri dusurulmeli (or. 6000) ya da daha buyuk bir kart kullanilmali.", file=sys.stderr)
        return 1
    if not yerel_mac:
        torch.cuda.empty_cache()
        print(f"Bellek testi gecti (en yuksek kullanim {torch.cuda.max_memory_allocated() / 1024**3:.1f} GB / {bellek_gb:.1f} GB).")

    baslangic = time.time()
    yarida_kesildi, kesilme_nedeni = False, None
    try:
        egitici.train()
    except KeyboardInterrupt:
        # Durdur dugmesine basildi: o ana kadar ogrenilen adaptor kaybedilmez, kaydedilip paketlenir.
        yarida_kesildi, kesilme_nedeni = True, "kullanici durdurdu"
        print(f"\nEgitim {egitici.state.global_step}. adimda durduruldu; o ana kadarki adaptor kaydediliyor.")
    except Exception as hata:  # beklenmeyen hata: emegi kaybetmemek icin adaptor kaydedilir, hata gizlenmez
        yarida_kesildi, kesilme_nedeni = True, f"{type(hata).__name__}: {hata}"
        print(f"\nHATA: egitim {egitici.state.global_step}. adimda kesildi: {kesilme_nedeni}\n"
              "O ana kadarki adaptor kaydediliyor.", file=sys.stderr)
    if yarida_kesildi and egitici.state.global_step == 0:
        print("HATA: hicbir egitim adimi tamamlanmadi; kaydedilecek adaptor yok.", file=sys.stderr)
        return 1
    degerlendirme = {} if yarida_kesildi else egitici.evaluate()
    kayiplar = [g["loss"] for g in egitici.state.log_history if "loss" in g]
    hedef = FT / "adapter"
    model.save_pretrained(str(hedef), safe_serialization=True)
    belirtecleyici.save_pretrained(str(hedef))
    adaptor = hedef / "adapter_model.safetensors"
    import peft
    import transformers
    kayit = {
        "temel_model": ayar["temel_model"], "gpu": gpu, "gpu_bellek_gb": round(bellek_gb, 1), "dort_bit_qlora": dort_bit,
        "deneme_calismasi": secenek.deneme, "mod": "deneme" if secenek.deneme else "hizli" if secenek.hizli else "tam",
        "tur_sayisi": epoch, "hizli_kotalar": kotalar, "egitim_ornegi": len(egitim), "dogrulama_ornegi": len(dogrulama),
        "uzunluk_nedeniyle_atlanan": egitim.atlanan, "sure_dakika": round((time.time() - baslangic) / 60, 1),
        "yarida_kesildi": yarida_kesildi, "kesilme_nedeni": kesilme_nedeni, "tamamlanan_adim": egitici.state.global_step, "toplam_adim": toplam_adim,
        "son_egitim_kaybi_adim_basina": round(kayiplar[-1], 4) if kayiplar else None,
        "dogrulama_kaybi": round(degerlendirme["eval_loss"], 4) if "eval_loss" in degerlendirme else None,
        "kayip_gecmisi": [{k: v for k, v in g.items() if k in ("step", "epoch", "loss", "eval_loss")} for g in egitici.state.log_history],
        "adaptor_sha256": hashlib.sha256(adaptor.read_bytes()).hexdigest(), "adaptor_boyutu_mb": round(adaptor.stat().st_size / 1024**2, 1),
        "surumler": {"torch": torch.__version__, "transformers": transformers.__version__, "peft": peft.__version__},
        "hiperparametreler": ayar,
    }
    (FT / "egitim_kaydi.json").write_text(json.dumps(kayit, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in kayit.items() if k not in ("kayip_gecmisi", "hiperparametreler")}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
