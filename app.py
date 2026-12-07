from datetime import datetime
import uuid
from db import fetch_products_and_stock, record_transaction
from rules import validate_stock_action
import streamlit as st

st.set_page_config(page_title="Mobil Depo & Stok Takip", layout="centered")


def init_session():
    st.session_state.setdefault("user", None)
    st.session_state.setdefault("search_history", [])
    st.session_state.setdefault("pending_queue", [])
    st.session_state.setdefault("offline_sim", False)


def push_history(query: str, label: str):
    q = query.strip()
    if not q:
        return
    hist = [x for x in st.session_state.search_history if x["query"].lower() != q.lower()]
    hist.insert(
        0, {"query": q, "label": label, "at": datetime.now().strftime("%H:%M:%S")}
    )
    st.session_state.search_history = hist[:10]


def flush_pending_queue():
    if not st.session_state.pending_queue or st.session_state.offline_sim:
        return
    remaining = []
    sent = 0
    for item in st.session_state.pending_queue:
        ok, _ = record_transaction(item)
        if ok:
            sent += 1
        else:
            remaining.append(item)
    st.session_state.pending_queue = remaining
    if sent:
        st.success(f"{sent} bekleyen işlem Supabase ile senkronize edildi.")


def login_screen():
    st.title("Depo ve Stok Takip Sistemi")
    st.caption("Mobil uyumlu stok giriş, çıkış, transfer ve sayım ekranı")
    with st.form("login_form"):
        username = st.text_input("Kullanıcı Adı", placeholder="personel1 veya sorumlu1")
        password = st.text_input("Şifre", type="password")
        role_hint = st.selectbox("Test Rolü", ["staff", "manager"])
        submitted = st.form_submit_button("Giriş Yap")
    if submitted and username.strip():
        st.session_state.user = {
            "username": username.strip(),
            "role": role_hint,
            "allowed_wh_id": None,
        }
        st.rerun()


init_session()
if not st.session_state.user:
    login_screen()
    st.stop()

user = st.session_state.user
st.sidebar.write(f"**Kullanıcı:** {user['username']} ({user['role']})")
st.session_state.offline_sim = st.sidebar.toggle(
    "Ağ Kesintisi Simüle Et", value=st.session_state.offline_sim
)
if st.sidebar.button("Bekleyen İşlemleri Eşitle"):
    flush_pending_queue()
if st.sidebar.button("Çıkış Yap"):
    st.session_state.user = None
    st.rerun()

flush_pending_queue()

# Verileri önbellekten hızlı yükle; ağ kesilirse önceki oturum verisini koru
try:
    if st.session_state.offline_sim:
        raise ConnectionError("Simüle edilen bağlantı kesintisi")
    products, warehouses, levels = fetch_products_and_stock()
    st.session_state.cached_catalog = (products, warehouses, levels)
except Exception:
    st.warning("Bağlantı yok/yavaş: Önbellekteki son katalog/stok verileri gösteriliyor.")
    products, warehouses, levels = st.session_state.get("cached_catalog", ([], [], []))

# Ürün Arama & Sorgulama
st.subheader("1. Ürün Sorgulama (Barkod / Kod / Ad)")
picked_from_hist = st.session_state.pop("hist_pick", "")
query = st.text_input(
    "Barkod No, Ürün Kodu veya Ürün Adı Girin",
    value=picked_from_hist,
    placeholder="Örn: 8690001001",
)

selected_product = None
if query.strip():
    ql = query.strip().lower()
    for p in products:
        if ql in (p["barcode"].lower(), p["sku"].lower()) or ql in p["name"].lower():
            selected_product = p
            break
    push_history(query, selected_product["name"] if selected_product else "Bulunamadı")

    if selected_product:
        total_qty = sum(
            lv["quantity"] for lv in levels if lv["product_id"] == selected_product["id"]
        )
        c1, c2, c3 = st.columns(3)
        c1.metric("Ürün", selected_product["name"])
        c2.metric("Toplam Stok", f"{total_qty} {selected_product['unit']}")
        c3.metric("Birim Fiyat", f"{selected_product['unit_price']} ₺")
    else:
        st.error("Ürün bulunamadı. Barkod numarasını veya kodu kontrol edin.")

# Arama Geçmişi
if st.session_state.search_history:
    st.markdown("#### Son Aramalar")
    for idx, h in enumerate(st.session_state.search_history):
        col_a, col_b = st.columns([4, 1])
        col_a.write(f"`{h['query']}` — {h['label']} ({h['at']})")
        if col_b.button("Aç", key=f"hbtn_{idx}"):
            st.session_state.hist_pick = h["query"]
            st.rerun()

# Stok Hareket Formu
if selected_product and warehouses:
    st.subheader("2. Stok Hareketi Kaydı")
    wh_map = {w["name"]: w["id"] for w in warehouses}
    tx_type = st.selectbox("İşlem Türü", ["IN", "OUT", "TRANSFER", "COUNT_ADJUST"])
    qty = st.number_input("Miktar", min_value=-999999, step=1, value=1)
    src_name = st.selectbox("Kaynak Depo", list(wh_map.keys()))
    tgt_name = (
        st.selectbox("Hedef Depo", list(wh_map.keys())) if tx_type == "TRANSFER" else None
    )
    note = st.text_input("Açıklama")

    if st.button("İşlemi Kaydet", type="primary"):
        src_id = wh_map[src_name]
        tgt_id = wh_map[tgt_name] if tgt_name else None
        cur_stock = next(
            (
                lv["quantity"]
                for lv in levels
                if lv["product_id"] == selected_product["id"] and lv["warehouse_id"] == src_id
            ),
            0,
        )
        ok, msg = validate_stock_action(
            tx_type=tx_type,
            quantity=int(qty),
            current_stock=cur_stock,
            role=user["role"],
            source_wh_id=src_id,
            target_wh_id=tgt_id,
            allowed_wh_id=user.get("allowed_wh_id"),
        )
        if not ok:
            st.error(msg)
        else:
            tx_payload = {
                "tx_type": tx_type,
                "product_id": selected_product["id"],
                "source_warehouse_id": src_id,
                "target_warehouse_id": tgt_id,
                "quantity_change": int(qty) if tx_type != "OUT" else -int(qty),
                "note": note.strip() or None,
                "client_tx_id": str(uuid.uuid4()),
                "created_by": user["username"],
            }
            if st.session_state.offline_sim:
                st.session_state.pending_queue.append(tx_payload)
                st.warning(
                    "İnternet yok: İşlem bekleyen kuyruğa alındı; bağlantı gelince gönderilecek."
                )
            else:
                saved, info = record_transaction(tx_payload)
                if saved:
                    st.success(info)
                    st.rerun()
                else:
                    st.error(info)
