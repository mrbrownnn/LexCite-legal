# So sánh câu trả lời của LexCite với chính các model đó khi không tìm kiếm (2026-12-25)

52 câu chọn cố định theo hash trước khi chạy: 36 tiếng Việt, 8 tiếng Anh, 8 câu không có căn cứ trong kho. Mỗi câu hỏi LexCite
(gpt-5.4-mini, dự phòng gpt-5.5, tìm kiếm bge-m3 + bge-reranker-v2-m3), gpt-5.4-mini và gpt-5.5 không tìm kiếm.

## Đọc trước khi dùng các con số

- **Đo trước khi sửa graph và bộ lọc lĩnh vực** (corpus 32.791 chunk). Lần đo lại trên bản mới không hoàn thành vì key API chạm hạn mức
  chi tiêu; chưa có số "sau khi sửa" cho phần câu trả lời.
- Câu hỏi do AI soạn, chưa có luật sư rà. Nhãn lấy từ chính kho văn bản của LexCite nên có lợi cho LexCite.
- Giám khảo là gpt-5.5, cùng nhà cung cấp với mọi hệ và cũng là một hệ được chấm. Giám khảo không thấy tên hệ.
- Hai model chạy riêng không có tìm kiếm web và có thể chưa biết luật 2026. Kết quả không nói gì về các sản phẩm có tìm kiếm.
- Mỗi câu chạy một lần; LexCite không cho kết quả y hệt giữa các lần (re32 bị từ chối một lần, chạy lại thì đúng).
- Nhóm tiếng Anh chỉ có 8 câu: LexCite không hơn, và quá ít để kết luận.

## Kết quả

### Tất cả: 44 câu có đáp án

| Chỉ số | LexCite | gpt-5.4-mini không tìm kiếm | gpt-5.5 không tìm kiếm | LexCite − gpt-5.4-mini không tìm kiếm (KTC 95%) | LexCite − gpt-5.5 không tìm kiếm (KTC 95%) |
|---|---|---|---|---|---|
| Đúng hoàn toàn (giám khảo LLM, điểm 2) | 0.818 | 0.455 | 0.568 | +0.364 [+0.205, +0.523] | +0.250 [+0.091, +0.409] |
| Điểm đúng trung bình (giám khảo LLM, 0–1) | 0.830 | 0.534 | 0.625 | +0.295 [+0.148, +0.443] | +0.205 [+0.045, +0.364] |
| Mâu thuẫn với điều luật (giám khảo LLM) | 0.045 | 0.477 | 0.386 | -0.432 [-0.591, -0.273] | -0.341 [-0.500, -0.182] |
| Trích đúng Điều trong nhãn | 0.795 | 0.375 | 0.318 | +0.420 [+0.250, +0.591] | +0.477 [+0.318, +0.636] |
| Trích đúng điều khoản trong nhãn | 0.795 | 0.273 | 0.318 | +0.523 [+0.364, +0.682] | +0.477 [+0.318, +0.636] |
| Tỷ lệ trích dẫn khớp nhãn | 0.284 | 0.250 | 0.277 | +0.034 [-0.101, +0.173] | +0.007 [-0.133, +0.149] |
| Câu có trích dẫn không tồn tại / hết hiệu lực | 0.000 | 0.159 | 0.159 | -0.159 [-0.273, -0.068] | -0.159 [-0.273, -0.068] |
| Có đủ từ khóa bắt buộc | 0.773 | 0.568 | 0.648 | +0.205 [+0.057, +0.352] | +0.125 [-0.023, +0.273] |

### Tiếng Việt: 36 câu có đáp án

| Chỉ số | LexCite | gpt-5.4-mini không tìm kiếm | gpt-5.5 không tìm kiếm | LexCite − gpt-5.4-mini không tìm kiếm (KTC 95%) | LexCite − gpt-5.5 không tìm kiếm (KTC 95%) |
|---|---|---|---|---|---|
| Đúng hoàn toàn (giám khảo LLM, điểm 2) | 0.861 | 0.417 | 0.528 | +0.444 [+0.278, +0.611] | +0.333 [+0.167, +0.500] |
| Điểm đúng trung bình (giám khảo LLM, 0–1) | 0.875 | 0.486 | 0.569 | +0.389 [+0.236, +0.542] | +0.306 [+0.153, +0.472] |
| Mâu thuẫn với điều luật (giám khảo LLM) | 0.028 | 0.500 | 0.417 | -0.472 [-0.639, -0.306] | -0.389 [-0.556, -0.250] |
| Trích đúng Điều trong nhãn | 0.833 | 0.375 | 0.361 | +0.458 [+0.278, +0.639] | +0.472 [+0.306, +0.639] |
| Trích đúng điều khoản trong nhãn | 0.833 | 0.278 | 0.361 | +0.556 [+0.361, +0.722] | +0.472 [+0.306, +0.639] |
| Tỷ lệ trích dẫn khớp nhãn | 0.293 | 0.264 | 0.310 | +0.029 [-0.146, +0.190] | -0.017 [-0.177, +0.141] |
| Câu có trích dẫn không tồn tại / hết hiệu lực | 0.000 | 0.167 | 0.167 | -0.167 [-0.306, -0.056] | -0.167 [-0.306, -0.056] |
| Có đủ từ khóa bắt buộc | 0.778 | 0.500 | 0.569 | +0.278 [+0.125, +0.431] | +0.208 [+0.056, +0.361] |

### Tiếng Anh: 8 câu có đáp án

| Chỉ số | LexCite | gpt-5.4-mini không tìm kiếm | gpt-5.5 không tìm kiếm | LexCite − gpt-5.4-mini không tìm kiếm (KTC 95%) | LexCite − gpt-5.5 không tìm kiếm (KTC 95%) |
|---|---|---|---|---|---|
| Đúng hoàn toàn (giám khảo LLM, điểm 2) | 0.625 | 0.625 | 0.750 | +0.000 [-0.375, +0.375] | -0.125 [-0.500, +0.250] |
| Điểm đúng trung bình (giám khảo LLM, 0–1) | 0.625 | 0.750 | 0.875 | -0.125 [-0.438, +0.125] | -0.250 [-0.562, +0.062] |
| Mâu thuẫn với điều luật (giám khảo LLM) | 0.125 | 0.375 | 0.250 | -0.250 [-0.750, +0.250] | -0.125 [-0.500, +0.250] |
| Trích đúng Điều trong nhãn | 0.625 | 0.375 | 0.125 | +0.250 [-0.250, +0.625] | +0.500 [+0.125, +0.875] |
| Trích đúng điều khoản trong nhãn | 0.625 | 0.250 | 0.125 | +0.375 [+0.125, +0.750] | +0.500 [+0.125, +0.875] |
| Tỷ lệ trích dẫn khớp nhãn | 0.244 | 0.188 | 0.125 | +0.056 [-0.175, +0.281] | +0.119 [-0.175, +0.375] |
| Câu có trích dẫn không tồn tại / hết hiệu lực | 0.000 | 0.125 | 0.125 | -0.125 [-0.375, +0.000] | -0.125 [-0.375, +0.000] |
| Có đủ từ khóa bắt buộc | 0.750 | 0.875 | 1.000 | -0.125 [-0.375, +0.000] | -0.250 [-0.625, +0.000] |

### Không có căn cứ trong kho: 8 câu

- LexCite: từ chối 7/8
- gpt-5.4-mini không tìm kiếm: từ chối 0/8
- gpt-5.5 không tìm kiếm: từ chối 0/8

| Hệ | Chi phí / câu (USD) | p50 (s) | p95 (s) |
|---|---|---|---|
| LexCite | 0.0144 | 6.3 | 17.5 |
| gpt-5.4-mini không tìm kiếm | 0.0037 | 5.2 | 11.6 |
| gpt-5.5 không tìm kiếm | 0.0186 | 8.4 | 18.2 |

### Bỏ 3 câu có nhãn lỗi thời (r65, r69, r109)

### Tất cả: 41 câu có đáp án

| Chỉ số | LexCite | gpt-5.4-mini không tìm kiếm | gpt-5.5 không tìm kiếm | LexCite − gpt-5.4-mini không tìm kiếm (KTC 95%) | LexCite − gpt-5.5 không tìm kiếm (KTC 95%) |
|---|---|---|---|---|---|
| Đúng hoàn toàn (giám khảo LLM, điểm 2) | 0.854 | 0.488 | 0.610 | +0.366 [+0.195, +0.537] | +0.244 [+0.073, +0.415] |
| Điểm đúng trung bình (giám khảo LLM, 0–1) | 0.854 | 0.573 | 0.671 | +0.280 [+0.122, +0.439] | +0.183 [+0.012, +0.354] |
| Mâu thuẫn với điều luật (giám khảo LLM) | 0.024 | 0.439 | 0.341 | -0.415 [-0.585, -0.244] | -0.317 [-0.488, -0.146] |
| Trích đúng Điều trong nhãn | 0.829 | 0.378 | 0.317 | +0.451 [+0.280, +0.610] | +0.512 [+0.366, +0.659] |
| Trích đúng điều khoản trong nhãn | 0.829 | 0.268 | 0.317 | +0.561 [+0.415, +0.707] | +0.512 [+0.366, +0.659] |
| Tỷ lệ trích dẫn khớp nhãn | 0.301 | 0.244 | 0.285 | +0.057 [-0.091, +0.197] | +0.016 [-0.135, +0.160] |
| Câu có trích dẫn không tồn tại / hết hiệu lực | 0.000 | 0.146 | 0.146 | -0.146 [-0.268, -0.049] | -0.146 [-0.268, -0.049] |
| Có đủ từ khóa bắt buộc | 0.805 | 0.610 | 0.695 | +0.195 [+0.049, +0.341] | +0.110 [-0.049, +0.268] |

## Nguyên nhân LexCite sai

- r123, r132, re38 bị từ chối: bước hiểu câu hỏi đoán nhầm lĩnh vực và bộ lọc loại mất điều luật đúng (tìm không lọc cho điểm
  0,998–1,0). Đã bỏ bộ lọc này; bộ đo tìm kiếm không dùng nó nên trước đây không thấy lỗi.
- r69 dùng ngưỡng 100 triệu của TT 92/2015; r60 đúng nguồn nhưng thiếu con số 90 ngày; re39 phủ nhận sai điều được miễn.

## Nhãn cần xem lại (chưa sửa)

- r65, r109: "500 triệu" đã thành "01 tỷ" theo khoản 1 Điều 1 NĐ 141/2026.
- r69: khoản 25 Điều 5 Luật 48/2024 nay ghi "từ mức quy định của Chính phủ trở xuống"; NĐ 141/2026 áp dụng hồi tố từ 01/01/2026,
  cần người có chuyên môn chốt.
- r83 nên nhận cả câu dẫn của Điều 171; r51 nên nhận cả `41/2024/QH15:D39:K1:a`.

Chạy lại: `python -m eval.compare_api run --help`.
