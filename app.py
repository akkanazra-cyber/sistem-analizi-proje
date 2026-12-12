from datetime import datetime
from db import fetch_all_data, save_count_and_variance, save_movement
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Kitap Depo & Stok Takip", layout="wide")

st.session_state.setdefault("user", None)
st.session_state.setdefault("search_history", [])
st.session_state.setdefault("offline_sim", False)
st.session_state.setdefault("pending_queue", [])


def add_history(query: str, result_text: str):
  q = query.strip()
  if not q:
    return
  items = [
      x for x in st.session_state.search_history if x["query"].lower() != q.lower()
  ]
  items.insert(
      0,
      {
          "query": q,
          "result": result_text,
          "time": datetime.now().strftime("%H:%M:%S"),
      },
  )
  st.session_state.search_history = items[:10]


# --- GİRİŞ EKRANI (PERSONEL vs SORUMLU AYRIMI) ---
if not st.session_state.user:
  st.title("Kitap Depo ve Stok Takip Sistemi")
  panel_tipi = st.radio(
      "Giriş Ekranı Seçin",
      ["Depo Personeli Girişi", "Depo Sorumlusu / Yönetici Girişi"],
      horizontal=True,
  )
  is_staff_login = panel_tipi.startswith("Depo Personeli")

  with st.form("login_form"):
    if is_staff_login:
      st.info("Personel ekranı: Kitap sorgulama, giriş, çıkış ve raf transferi.")
      kullanici_id = st.text_input("Personel Kodu", value="P01")
      ad_soyad = st.text_input("Ad Soyad", value="Depo Personeli (test)")
      rol = "personel"
    else:
      st.warning(
          "Sorumlu/Yönetici ekranı: Tüm stoklar, son işlem yapan kişi, sayım farkı ve hareket geçmişi."
      )
      kullanici_id = st.selectbox("Sorumlu Hesabı", ["U01", "U02"])
      ad_soyad = (
          "Depo Sorumlusu (test)"
          if kullanici_id == "U01"
          else "Depo Yöneticisi (test)"
      )
      rol = "sorumlu"

    _sifre = st.text_input("Şifre", type="password", value="demo123")
    submitted = st.form_submit_button("Giriş Yap", type="primary")

  if submitted:
    st.session_state.user = {
        "kullanici_id": kullanici_id.strip() or "P01",
        "ad_soyad": ad_soyad.strip() or "Kullanıcı",
        "rol": rol,
    }
    st.rerun()
  st.stop()

user = st.session_state.user
is_sorumlu = user["rol"] == "sorumlu"

# --- SOL MENÜ ---
st.sidebar.markdown(
    f"### {'Sorumlu / Yönetici Paneli' if is_sorumlu else 'Personel Paneli'}"
)
st.sidebar.write(f"**{user['ad_soyad']}** (`{user['kullanici_id']}`)")
st.session_state.offline_sim = st.sidebar.toggle(
    "Ağ Kesintisi Simüle Et", value=st.session_state.offline_sim
)

if st.session_state.pending_queue and not st.session_state.offline_sim:
  if st.sidebar.button("Bekleyen İşlemleri Gönder"):
    sent = 0
    left = []
    for item in st.session_state.pending_queue:
      ok, _, _ = save_movement(**item)
      if ok:
        sent += 1
      else:
        left.append(item)
    st.session_state.pending_queue = left
    if sent:
      st.sidebar.success(f"{sent} bekleyen işlem kaydedildi.")
      st.rerun()

if st.sidebar.button("Çıkış Yap"):
  st.session_state.user = None
  st.rerun()

# --- VERİ YÜKLEME + ÖNBELLEK ---
try:
  if st.session_state.offline_sim:
    raise ConnectionError("Bağlantı simülasyonu açık.")
  data = fetch_all_data()
  st.session_state.last_good_data = data
except Exception:
  st.warning(
      "Bağlantı yok/yavaş: Önbellekteki son veriler gösteriliyor. "
      f"Bekleyen işlem sayısı: {len(st.session_state.pending_queue)}"
  )
  data = st.session_state.get(
      "last_good_data",
      {
          "kitaplar": [],
          "depolar": [],
          "raflar": [],
          "kullanicilar": [],
          "stok_raf": [],
          "stok_ozet": [],
          "hareketler": [],
          "sayimlar": [],
      },
  )

kitaplar = data["kitaplar"]
depolar = data["depolar"]
raflar = data["raflar"]
kullanicilar = data["kullanicilar"]
stok_raf = data["stok_raf"]
stok_ozet = data["stok_ozet"]
hareketler = data["hareketler"]
sayimlar = data["sayimlar"]

user_name_map = {k["kullanici_id"]: k["ad_soyad"] for k in kullanicilar}
user_name_map.setdefault("P01", "Depo Personeli (test)")
raf_label_map = {r["raf_id"]: f"{r['depo_id']} - {r['raf_kodu']}" for r in raflar}
ozet_map = {o["kitap_id"]: o for o in stok_ozet}

# Her kitap için en son işlemi yapan kişiyi ve zamanı bul (hareketler tarih azalan sırada)
son_islem_map = {}
for h in hareketler:
  kid = h.get("kitap_id")
  if kid and kid not in son_islem_map:
    uid = h.get("kullanici_id", "-")
    son_islem_map[kid] = {
        "kisi": f"{user_name_map.get(uid, uid)} ({uid})",
        "tur": h.get("hareket_turu", "-"),
        "tarih": str(h.get("tarih", ""))[:19],
    }

# --- TÜM KİTAPLAR TABLOSU ---
tum_satirlar = []
for k in kitaplar:
  kid = k["kitap_id"]
  oz = ozet_map.get(kid, {})
  son = son_islem_map.get(kid, {})
  tum_satirlar.append({
      "Kitap ID": kid,
      "ISBN": k.get("isbn") or "Eksik",
      "Kitap Adı": k["kitap_adi"],
      "Yazar": k["yazar"],
      "Merkez (D01)": int(oz.get("merkez_depo", 0)),
      "Şube (D02)": int(oz.get("sube_depo", 0)),
      "Toplam Stok": int(oz.get("toplam_stok", 0)),
      "Kritik Eşik": int(k.get("kritik_stok_seviyesi", 0)),
      "Durum": oz.get("durum", "Normal"),
      "Son İşlem Yapan": son.get("kisi", "-"),
      "Son İşlem Türü": son.get("tur", "-"),
      "Son İşlem Zamanı": son.get("tarih", "-"),
  })
# Sütunları önceden tanımlıyoruz. Kitap listesi boş geldiğinde de
# DataFrame'in kolonları korunur ve arama sırasında KeyError oluşmaz.
tum_sutunlar = [
    "Kitap ID",
    "ISBN",
    "Kitap Adı",
    "Yazar",
    "Merkez (D01)",
    "Şube (D02)",
    "Toplam Stok",
    "Kritik Eşik",
    "Durum",
    "Son İşlem Yapan",
    "Son İşlem Türü",
    "Son İşlem Zamanı",
]
df_tum = pd.DataFrame(tum_satirlar, columns=tum_sutunlar)

# --- SEKMELER ---
if is_sorumlu:
  tab_liste, tab_sayim, tab_islem, tab_gecmis = st.tabs([
      "Tüm Kitaplar & Son İşlem Yapan",
      "Sayım & Fark İnceleme",
      "Stok Hareketi",
      "Hareket Geçmişi",
  ])
else:
  tab_liste, tab_islem = st.tabs(
      ["Kitap Sorgulama & Stoklar", "Giriş / Çıkış / Transfer"]
  )

with tab_liste:
  st.subheader("Tüm Kitaplar, Stok Miktarları ve Son İşlem Yapan Kişi")
  picked = st.session_state.pop("picked_query", "")
  arama = st.text_input(
      "Barkod / ISBN, Kitap Adı, Yazar veya Kitap ID ile Ara",
      value=picked,
      placeholder="Örn: 9786052261002, K002 veya Köpek Kalbi",
  )

  filt = df_tum.copy()
  if arama.strip():
    ql = arama.strip().lower()
    mask = (
        filt["Kitap ID"].astype(str).str.lower().str.contains(ql, na=False)
        | filt["ISBN"].astype(str).str.lower().str.contains(ql, na=False)
        | filt["Kitap Adı"].astype(str).str.lower().str.contains(ql, na=False)
        | filt["Yazar"].astype(str).str.lower().str.contains(ql, na=False)
    )
    filt = filt[mask]
    ilk_ad = filt.iloc[0]["Kitap Adı"] if not filt.empty else "Bulunamadı"
    add_history(arama, ilk_ad)

  if not filt.empty and is_sorumlu:
    c1, c2, c3 = st.columns(3)
    c1.metric("Listelenen Kitap", len(filt))
    c2.metric("Toplam Kitap Adedi", int(filt["Toplam Stok"].sum()))
    c3.metric(
        "Kritik / Stok Yok",
        int(filt["Durum"].isin(["KRİTİK", "STOK YOK"]).sum()),
    )

  st.dataframe(filt, use_container_width=True, hide_index=True)

  if st.session_state.search_history:
    st.markdown("#### Arama Geçmişi")
    for idx, h in enumerate(st.session_state.search_history):
      col_a, col_b = st.columns([4, 1])
      col_a.write(f"`{h['query']}` → {h['result']} *({h['time']})*")
      if col_b.button("Tekrar Aç", key=f"hist_btn_{idx}"):
        st.session_state.picked_query = h["query"]
        st.rerun()

if is_sorumlu:
  with tab_sayim:
    st.subheader("Fiziksel Sayım ve Sayım Farkı Analizi")
    st.caption(
        "Sayım sırasında girilen fiili miktar ile sistemdeki raf stoku arasındaki fark "
        "anında hesaplanır; sıfırdan farklıysa sapma (eksik/fazla) net gösterilir."
    )
    if kitaplar and raflar:
      k_sec = st.selectbox(
          "Kitap Seçin",
          kitaplar,
          format_func=lambda x: f"{x['kitap_id']} - {x['kitap_adi']} (ISBN: {x.get('isbn') or '-'})",
          key="sayim_kitap",
      )
      r_sec = st.selectbox(
          "Raf Seçin",
          raflar,
          format_func=lambda r: f"{r['raf_id']} ({r['depo_id']} - Raf {r['raf_kodu']})",
          key="sayim_raf",
      )

      sistem_miktar = next(
          (
              int(s["miktar"])
              for s in stok_raf
              if s["kitap_id"] == k_sec["kitap_id"] and s["raf_id"] == r_sec["raf_id"]
          ),
          0,
      )
      sayilan_miktar = st.number_input(
          "Fiziksel Sayılan Miktar", min_value=0, step=1, value=sistem_miktar
      )
      fark = int(sayilan_miktar) - sistem_miktar

      m1, m2, m3 = st.columns(3)
      m1.metric("Sistem Miktarı", sistem_miktar)
      m2.metric("Sayılan Miktar", int(sayilan_miktar))
      m3.metric("Sayım Farkı", f"{fark:+d}")

      if fark < 0:
        st.error(
            f"SAYIM HATASI (EKSİK): Rafta {abs(fark)} adet kitap eksik görünüyor."
        )
      elif fark > 0:
        st.warning(
            f"SAYIM HATASI (FAZLA): Rafta {fark} adet kitap fazla görünüyor."
        )
      else:
        st.success("SAYIM UYUMLU: Sistem miktarı ile sayım aynı.")

      sayim_not = st.text_input("Sayım / Fark Notu", key="sayim_not")
      if st.button("Sayımı Onayla ve Kaydet", type="primary"):
        ok, msg = save_count_and_variance(
            kitap_id=k_sec["kitap_id"],
            raf_id=r_sec["raf_id"],
            sistem_miktari=sistem_miktar,
            sayilan_miktar=int(sayilan_miktar),
            sayan_kullanici_id=user["kullanici_id"],
            onaylayan_kullanici_id=user["kullanici_id"],
            aciklama=sayim_not.strip() or None,
        )
        if ok:
          st.success(msg)
          st.rerun()
        else:
          st.error(msg)

    if sayimlar:
      st.markdown("#### Son Sayım Kayıtları")
      st.dataframe(pd.DataFrame(sayimlar), use_container_width=True, hide_index=True)

with tab_islem:
  st.subheader("Stok Giriş / Çıkış / Raf Transferi")
  if kitaplar and raflar:
    k_op = st.selectbox(
        "Kitap",
        kitaplar,
        format_func=lambda x: f"{x['kitap_id']} - {x['kitap_adi']}",
        key="op_kitap",
    )
    tur = st.selectbox("Hareket Türü", ["GIRIS", "CIKIS", "TRANSFER"], key="op_tur")
    miktar = st.number_input("Miktar", min_value=1, step=1, value=1, key="op_miktar")

    kaynak_raf_id = None
    hedef_raf_id = None

    if tur == "GIRIS":
      r_hedef = st.selectbox(
          "Hedef Raf",
          raflar,
          format_func=lambda r: f"{r['raf_id']} ({r['depo_id']} - {r['raf_kodu']})",
          key="op_hedef_giris",
      )
      hedef_raf_id = r_hedef["raf_id"]
    elif tur == "CIKIS":
      r_kaynak = st.selectbox(
          "Kaynak Raf",
          raflar,
          format_func=lambda r: f"{r['raf_id']} ({r['depo_id']} - {r['raf_kodu']})",
          key="op_kaynak_cikis",
      )
      kaynak_raf_id = r_kaynak["raf_id"]
    else:
      r_kaynak = st.selectbox(
          "Kaynak Raf",
          raflar,
          format_func=lambda r: f"{r['raf_id']} ({r['depo_id']} - {r['raf_kodu']})",
          key="op_kaynak_tr",
      )
      r_hedef = st.selectbox(
          "Hedef Raf",
          raflar,
          format_func=lambda r: f"{r['raf_id']} ({r['depo_id']} - {r['raf_kodu']})",
          key="op_hedef_tr",
      )
      kaynak_raf_id = r_kaynak["raf_id"]
      hedef_raf_id = r_hedef["raf_id"]

    aciklama = st.text_input("Açıklama", key="op_aciklama")

    if st.button("Hareketi Kaydet", type="primary", key="op_kaydet"):
      if tur in ("CIKIS", "TRANSFER"):
        mevcut_raf_stok = next(
            (
                int(s["miktar"])
                for s in stok_raf
                if s["kitap_id"] == k_op["kitap_id"] and s["raf_id"] == kaynak_raf_id
            ),
            0,
        )
        if int(miktar) > mevcut_raf_stok:
          st.error(
              f"Yetersiz raf stoku! Mevcut: {mevcut_raf_stok}, istenen: {int(miktar)}."
          )
          st.stop()

      if tur == "TRANSFER" and kaynak_raf_id == hedef_raf_id:
        st.error("Transferde kaynak raf ve hedef raf aynı olamaz.")
        st.stop()

      kwargs = {
          "hareket_turu": tur,
          "kitap_id": k_op["kitap_id"],
          "miktar": int(miktar),
          "kullanici_id": user["kullanici_id"],
          "kaynak_raf_id": kaynak_raf_id,
          "hedef_raf_id": hedef_raf_id,
          "aciklama": aciklama.strip() or None,
      }

      if st.session_state.offline_sim:
        st.session_state.pending_queue.append(kwargs)
        st.warning("Bağlantı simülasyonu açık: İşlem bekleyen kuyruğa alındı.")
      else:
        ok, msg, _ = save_movement(**kwargs)
        if ok:
          st.success(msg)
          st.rerun()
        else:
          st.error(msg)

if is_sorumlu:
  with tab_gecmis:
    st.subheader("Tüm Stok Hareketleri (Kim, Ne Zaman, Hangi Raf)")
    if hareketler:
      h_rows = []
      for h in hareketler:
        uid = h.get("kullanici_id", "-")
        h_rows.append({
            "Hareket ID": h.get("hareket_id"),
            "Tür": h.get("hareket_turu"),
            "Kitap ID": h.get("kitap_id"),
            "Kaynak Raf": raf_label_map.get(h.get("kaynak_raf_id"), "-"),
            "Hedef Raf": raf_label_map.get(h.get("hedef_raf_id"), "-"),
            "Miktar": h.get("miktar"),
            "İşlemi Yapan": f"{user_name_map.get(uid, uid)} ({uid})",
            "Tarih": str(h.get("tarih", ""))[:19],
            "Açıklama": h.get("aciklama") or "-",
        })
      st.dataframe(pd.DataFrame(h_rows), use_container_width=True, hide_index=True)
