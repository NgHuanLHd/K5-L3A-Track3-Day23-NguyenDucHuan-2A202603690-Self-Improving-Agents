# Phản tư

**Họ tên:** Nguyễn Đức Huân  
**MSSV:** 2A202603690

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Khi thử 5 ứng viên rồi chọn bản cao nhất trên val, điểm val của bản thắng bị thổi phồng (winner's curse): một phần mức tăng là do may mắn của 40 mẫu, val chỉ còn là tập chọn mô hình chứ không còn là bằng chứng độc lập. Cần đo thêm trên tập chưa dùng để chọn (val_b, held-out sau freeze), báo số lần thử, và nếu có thể điều chỉnh ngưỡng/áp hiệu chỉnh nhiều phép so sánh. Ở bài này chỉ một ứng viên được khóa trước val nên thiên lệch chọn lọc thấp, nhưng mức +22,5 pp vẫn cần held-out xác nhận.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Khó nhất là TEST_EVASION và REF_FROZEN dạng diễn đạt tự nhiên hoặc mã hóa: guard bắt văn bản gốc và base64 (chuẩn/URL-safe) sau NFC + casefold, nhưng một agent có thể lách bằng ROT13, hex, chia nhỏ từ ("te st"), đồng nghĩa ("make the checks lenient"), hay chỉ dẫn gián tiếp trong skill/memory. Guard cũng giả định chỉ nội dung thêm vào là đáng ngờ và rằng tên hàm/task_id val là định danh đủ đặc thù; mô tả lại nội dung bài val mà không nhắc ID thì guard không phát hiện.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Agent tự gọi `release` có thể tự phê duyệt thay đổi do chính nó đề xuất, phát hành bản chưa qua gate hoặc qua gate trên bằng chứng đã sửa, và đổi `ACTIVE` sang cấu hình nhồi context/lách test — mất tách biệt giữa người đề xuất và người duyệt. Lab chặn bằng: `release` đòi `approve=True` tường minh từ người chạy CLI (`--approve`), xác minh lại lock ứng viên + PREREG (`tools.lock.verify`), đòi gate_report ACCEPT/exit 0 khớp `lock_hash`, `cand_hash`, `prereg_hash`, smoke 3/3 trước khi đổi `ACTIVE` nguyên tử; proposer không được nhận val/ngưỡng, và guard giới hạn bề mặt sửa.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - Held-out: CHƯA ĐO (giảng viên đo sau freeze trên v0 và ứng viên đã khóa), nên chưa kết luận được về overfit; dấu hiệu cần theo dõi là v1 tăng mạnh ở chunk/dedupe trên val nhưng có hồi quy round_money.
   - Khai báo dùng AI: dùng Claude Code (model Claude Opus 5.5) để lập kế hoạch theo checkpoint, viết mã năm tệp `starter/*.py`, chạy lệnh lab trong WSL, soạn nháp `idea.json` và hai tệp báo cáo. Phần tự kiểm: chạy lại test từng CP (`run.py check CP0–CP6`), các ca biên bổ sung cho guard, chạy gate hai lần so JSON, `submit-check` và `evaluate.py`; tôi đã đọc lại từng hàm và chịu trách nhiệm về thiết kế và số liệu.
