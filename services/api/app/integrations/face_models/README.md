# Mô hình so khuôn mặt

Chạy ngay trên máy chủ GoAn, không gửi ảnh ra ngoài. Nguồn: https://github.com/opencv/opencv_zoo

| File | Việc | Giấy phép | SHA-256 |
|---|---|---|---|
| `face_detection_yunet_2023mar.onnx` | Tìm khuôn mặt (YuNet, © 2020 Shiqi Yu) | MIT | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| `face_recognition_sface_2021dec_int8.onnx` | So hai khuôn mặt (SFace) | Apache 2.0 | `2b0e941e6f16cc048c20aee0c8e31f569118f65d702914540f7bfdc14048d78a` |

Ngưỡng 0,363 là số nhà làm mô hình công bố, chưa đo trên ảnh tài xế GoAn. Đổi ở `FACE_MATCH_THRESHOLD`.
Mô hình không phân biệt được người thật với ảnh chụp lại từ màn hình.
