# ADR-003: Hợp đồng extraction có version

**Trạng thái:** accepted

Schema JSON của CV và JD là hợp đồng có version. Thay đổi schema cần migration rõ ràng hoặc ADR mới được chấp nhận. Module extract chạy một lần cho mỗi phiên bản CV; scoring chỉ đọc các trường đã kiểm tra hợp lệ.
