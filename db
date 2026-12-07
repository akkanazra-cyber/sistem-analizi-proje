import streamlit as st
from supabase import Client, create_client


@st.cache_resource
def get_supabase_client() -> Client:
    url = st.secrets["supabase"]["url"]
    key = st.secrets["supabase"]["anon_key"]
    return create_client(url, key)


@st.cache_data(ttl=30)
def fetch_products_and_stock():
    sb = get_supabase_client()
    products = sb.table("products").select("*").order("name").execute().data or []
    warehouses = (
        sb.table("warehouses").select("*").eq("is_active", True).order("name").execute().data or []
    )
    levels = sb.table("stock_levels").select("*").execute().data or []
    return products, warehouses, levels


def record_transaction(payload: dict) -> tuple[bool, str]:
    """
    payload içinde 'client_tx_id' zorunludur; aynı işlem iki kez basılırsa
    unique constraint ile çift kayıt engellenir.
    """
    sb = get_supabase_client()
    try:
        sb.table("stock_transactions").insert(payload).execute()
        fetch_products_and_stock.clear()
        return True, "İşlem kalıcı veritabanına kaydedildi."
    except Exception as exc:
        msg = str(exc)
        if "duplicate key" in msg or "client_tx_id" in msg:
            return False, "Bu işlem daha önce zaten kaydedilmiş (çift gönderim engellendi)."
        return False, f"Veritabanı kayıt hatası: {msg}"
