# quanly/utils.py

from .models import NguyenLieu, MenuItem

def update_menu_item_availability_by_ingredient(nguyen_lieu_id):
    """
    Cập nhật trạng thái 'is_available' của các MenuItem dựa trên
    số lượng tồn kho của một nguyên liệu cụ thể.
    """
    try:
        nguyen_lieu = NguyenLieu.objects.get(pk=nguyen_lieu_id)
        
        # Tìm tất cả các món ăn có sử dụng nguyên liệu này
        # Dùng prefetch_related để tối ưu, tránh N+1 query
        items_to_check = MenuItem.objects.filter(dinh_luong__nguyen_lieu=nguyen_lieu).distinct().prefetch_related('dinh_luong__nguyen_lieu')
        
        for item in items_to_check:
            # Giả định món ăn có thể làm được
            can_be_made = True
            # Kiểm tra TẤT CẢ các nguyên liệu của món ăn này
            for dinh_luong in item.dinh_luong.all():
                if dinh_luong.nguyen_lieu.so_luong_ton < dinh_luong.so_luong_can:
                    can_be_made = False
                    break # Chỉ cần một nguyên liệu thiếu là đủ để dừng
            
            # Chỉ cập nhật vào database nếu trạng thái có thay đổi
            if item.is_available != can_be_made:
                item.is_available = can_be_made
                item.save(update_fields=['is_available'])
    except NguyenLieu.DoesNotExist:
        pass