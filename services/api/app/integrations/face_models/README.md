# Mô hình so khuôn mặt

Chạy ngay trên máy chủ GoAn, không gửi ảnh ra ngoài. Nguồn: https://github.com/opencv/opencv_zoo

| File | Việc | Giấy phép | SHA-256 |
|---|---|---|---|
| `face_detection_yunet_2023mar.onnx` | Tìm khuôn mặt (YuNet, © 2020 Shiqi Yu) | MIT | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| `face_recognition_sface_2021dec_int8.onnx` | So hai khuôn mặt (SFace) | Apache 2.0 | `2b0e941e6f16cc048c20aee0c8e31f569118f65d702914540f7bfdc14048d78a` |
| `MiniFASNetV2.onnx` | Phân biệt người thật với ảnh chụp lại (vùng cắt 2,7 lần mặt) | Apache 2.0 | `b32929adc2d9c34b9486f8c4c7bc97c1b69bc0ea9befefc380e4faae4e463907` |
| `MiniFASNetV1SE.onnx` | Như trên, vùng cắt 4 lần mặt | Apache 2.0 | `ebab7f90c7833fbccd46d3a555410e78d969db5438e169b6524be444862b3676` |

Hai file MiniFASNet lấy từ https://github.com/yakhyo/face-anti-spoofing (gốc: minivision-ai/Silent-Face-Anti-Spoofing).

Đo ngày 29/12/2026 trên LFW (2.200 cặp, gần như không có người Việt, nên trên tài xế GoAn số sẽ kém hơn):

| `FACE_MATCH_THRESHOLD` | Nhận đúng người | Nhầm người lạ | Nhận đúng khi ảnh rất tối |
|---|---|---|---|
| 0,363 (nhà làm mô hình công bố) | 99,3% | 0,14% | 94,6% |
| 0,40 (đang dùng) | 98,8% | 0,034% | 92,0% |
| 0,45 | 97,4% | 0,004% | 84,9% |

Ảnh phẳng xoay nghiêng 30 đến 45 độ không qua được bước quay đầu lần nào, xoay 60 độ qua 27%. `FACE_LIVE_THRESHOLD` chưa đo được
trên ảnh giả thật; 5,6% ảnh người thật của LFW nằm dưới mức 0,3, nên dưới mức này máy chỉ hỏi lại rồi nhờ người xem, không tạm dừng ai.

Giới hạn: máy chủ không biết ảnh đến từ camera hay từ file. Người sửa được app và có sẵn ảnh thật của tài xế ở cả ba hướng vẫn qua được.
