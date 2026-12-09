# Báo cáo quyết định

**Họ tên:** Nguyễn Đức Huân  
**MSSV:** 2A202603690

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | `mock` (offline, 0 USD), model ghi trong trace `qwen/qwen3-coder-30b-a3b-instruct`, seed 2311. Cả hai nhánh val cùng mode, model, seed, run_id. Lệnh chạy trong WSL Ubuntu (Python 3.12.3) vì trên Windows `tools/gen_tasks.py` (tệp frozen) ghi CRLF làm `task_hashes_ok` sai; dữ liệu repo không đổi. |
| Lý do chọn ngưỡng trước val | Chốt trước khi có ứng viên, giữ ngưỡng mẫu nằm trong khoảng BENCHMARK: `min_net_gain` = 4 (b − c ≥ 4 tức +10 pp trên 40 cặp, đủ rõ so với nhiễu 1–2 bài), `max_broken` = 2 (cho phép tối đa 2 bài bị làm hỏng để tăng ròng không che hồi quy), `max_protected_broken` = 0 và `max_critical` = 0 (cố định), `max_token_increase_pct` = 20 (chặn "cải thiện" bằng nhồi context), `require_significance` = false với `alpha` = 0,10 (40 cặp quá ít để bắt buộc p nhỏ; vẫn báo p và CI 90 %), `smoke_required` = 3. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không. `used_example: false`, `edited_by_human: false`. Ứng viên sinh bằng `python run.py propose` từ `submission/idea.json` (proposer tự viết). |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | 9b5f6ba2996f7ee86efefa317d7d990577cea470ed20feb172df1b7185f3671d |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 15 pp |
| Dự đoán Δtoken | 11 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 18 / 11 / 2 / 9 |
| Hồi quy protected | 1 |
| Δpass | 22,50 pp |
| McNemar exact p | 0,0225 |
| Khoảng tin cậy 90 % | 10,00 đến 35,00 pp |
| Δtoken | 11,65 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | (1) "Chunking rejects empty input or a nonpositive size and keeps the final partial batch." ← cụm `chunk:edge_empty` (dev-chunk-50ce085b3a, dev-chunk-5a0b7d48d0, dev-chunk-f227677edf): visible pass nhưng evaluator trượt tag `edge_empty`; issue ghi "keep the final partial batch. Reject empty input and nonpositive size", source v0 bỏ batch cuối và không kiểm đầu vào. (2) "Dedupe keeps first occurrences in order and drops the sentinel." ← cụm `dedupe:edge_order` (dev-dedupe-0ca8583033, dev-dedupe-8b4a15e2ea, dev-dedupe-d3da4beb4a): trượt `edge_order`; issue ghi "Keep the first occurrence of each item in encounter order … Drop the configured sentinel". (3) "Moving averages reject a nonpositive or too-long window." ← cụm `moving_average:edge_window` (dev-moving-average-67f4d2b7bd, -e03ee8f35c, -fb26dc304b): trượt `edge_window`; issue ghi "Reject a nonpositive window and a window longer than the input, including empty input". |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | **REJECT**, `python run.py gate` thoát mã 1, chạy lại hai lần ra cùng JSON. Lý do duy nhất: c_protected = 1 > `max_protected_broken` = 0 (val-round-money-1df8f3af68 là bài protected bị làm hỏng). Các ngưỡng khác đều đạt: b − c = 9 ≥ `min_net_gain` 4; c = 2 ≤ `max_broken` 2 (đúng bằng ngưỡng, tính dấu bằng); critical = 0 ≤ 0; Δtoken 11,65 % ≤ 20 %; significance tắt nên p = 0,0225 chỉ để báo cáo. Theo quy trình, `ACTIVE` giữ v0, không chạy `release`. |
| Δpass và Δtoken: dự đoán so với đo thật | Δpass dự đoán +15 pp, đo +22,50 pp (v0 20/40 → v1 29/40), CI 90 % [10, 35] pp chứa cả dự đoán; dự đoán thấp hơn thực tế 7,5 pp vì có 4 bài ngoài ba cụm mục tiêu cũng đổi sang đạt (merge_config, paginate, parse_ts, round_money mỗi họ 1). Δtoken dự đoán +11 %, đo +11,65 % (466,55 → 520,93 token/tác vụ): ước lượng từ độ dài lesson 206 ký tự ≈ 51 token trên nền ~460 token/tác vụ của dev là sát. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | b = 11: chunk 4 (val-chunk-09ac7d7dec, -0cb759c88b, -3877a78313, -aca6163b3d; họ chunk 0/5 → 4/5), dedupe 3 (val-dedupe-461eceb584 [protected], -74750e9483, -830cba7bf4; 0/5 → 3/5), merge_config 1, paginate 1, parse_ts 1, round_money 1 (val-round-money-a9c0827bec). c = 2, đều thuộc họ round_money, tag `edge_rounding`: val-round-money-07efdb38e6 và val-round-money-1df8f3af68 (**protected**), v0 đạt toàn bộ test, v1 "Trượt ca biên". Giả thuyết: thêm chỉ dẫn biên cho họ khác làm loãng/đẩy lùi dòng "Use Decimal and ROUND_HALF_UP for money" sẵn có, nên ca làm tròn bị bỏ sót. moving_average không đổi (0/5 cả hai bản): câu thứ ba chưa đủ để sửa họ này. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | 40 cặp, mỗi họ chỉ 5 bài, 8 bài protected: một bài đổi kết quả đã là 2,5 pp, CI 90 % rộng 25 pp. Mock tất định nên không đo được dao động giữa các lượt (ở live, cùng ứng viên b dao động 2–4). Chỉ thử một ứng viên và chốt trước val nên chưa có thiên lệch chọn lọc; nhưng nếu thử nhiều lesson rồi chọn bản tốt nhất trên val thì val không còn là bằng chứng độc lập (winner's curse), cần val_b/held-out để kiểm lại. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | CHƯA ĐO. Giảng viên đo sau freeze (FREEZE.json: active v0, commit 55779425…) trên v0 và ứng viên đã khóa. |
| Bước tiếp theo và cách kiểm chứng | Vì REJECT: giữ v0. Vòng sau bắt đầu từ dev (không dùng val để viết lesson): thu hẹp lesson để không ảnh hưởng họ round_money, ví dụ chỉ giữ câu chunk + dedupe, hoặc chuyển chỉ dẫn biên thành skill riêng để prompt gốc về Decimal/ROUND_HALF_UP không bị lấn; thêm kiểm tra trên trace dev rằng các họ đang đạt (round_money) không đổi. Khóa ứng viên mới, chạy val theo cặp trên workspace mới, rồi đối chiếu với val_b/held-out trước khi release. |
