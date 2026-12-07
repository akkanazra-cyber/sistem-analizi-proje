def validate_stock_action(
    tx_type: str,
    quantity: int,
    current_stock: int,
    role: str,
    source_wh_id: str | None,
    target_wh_id: str | None,
    allowed_wh_id: str | None,
) -> tuple[bool, str]:
    if quantity <= 0:
        return False, "Miktar 0'dan büyük olmalıdır."

    if role == "staff" and tx_type == "COUNT_ADJUST":
        return False, "Yetkisiz işlem: Sayım düzeltmesi yalnızca Depo Sorumlusu yapabilir."

    if role == "staff" and allowed_wh_id and source_wh_id and source_wh_id != allowed_wh_id:
        return False, "Yetkisiz depo: Kendi atanmış depo alanınız dışında işlem yapamazsınız."

    if tx_type in ("OUT", "TRANSFER"):
        if quantity > current_stock:
            return (
                False,
                f"Yetersiz stok! Mevcut stok: {current_stock}, talep edilen: {quantity}.",
            )

    if tx_type == "TRANSFER":
        if not source_wh_id or not target_wh_id:
            return False, "Transfer için kaynak ve hedef konum seçilmelidir."
        if source_wh_id == target_wh_id:
            return False, "Kaynak ve hedef konum aynı olamaz."

    return True, "Geçerli"
