# Câu hỏi đưa cho kế toán

Console đã tự lập sổ, tính lương và soạn hoá đơn, nhưng các điểm dưới đây luật cho nhiều cách hiểu hoặc tuỳ công ty chọn.
Đưa trang này cho kế toán dịch vụ trước khi công ty có doanh thu đầu tiên. Cột bên phải là cách máy đang làm: đúng thì để nguyên, khác thì báo lại để sửa.

## Trả lời trước tiên

Ba câu này quyết định dùng bộ sổ nào và có xuất hoá đơn được hay không.

| Câu hỏi | Máy đang làm |
|---|---|
| 1. Công ty nộp thuế GTGT và thuế thu nhập doanh nghiệp theo cách nào: tỉ lệ % trên doanh thu, hay khấu trừ và tính trên lãi? Lái hộ chịu tỉ lệ GTGT 5% hay 3%? | Có đủ các cách, chọn ở phòng Kế toán, mục Sổ sách. Chưa chốt thì sổ ghi rõ là bản xem trước và hoá đơn chưa gửi được |
| 2. Doanh thu của GoAn là cả cước khách trả hay chỉ phần hoa hồng? Khách đang trả thẳng cho tài xế | Chọn được cả hai ở Sổ sách, mặc định là phần hoa hồng |
| 3. Có phải dùng hoá đơn khởi tạo từ máy tính tiền không? (Nghị định 254/2026, Điều 6) | Chưa có. Nếu phải có thì đây là phần phải làm thêm |

## Thuế và sổ

| Câu hỏi | Máy đang làm |
|---|---|
| 4. Tính thuế TNDN theo tỉ lệ thì có trừ thuế GTGT ra khỏi doanh thu trước không? | Có trừ |
| 5. Thẻ quà lúc bán, tiền phạt thu được, thu nhập khác có tính vào doanh thu bán hàng không? | Thẻ quà: có. Thu khác: chỉ khi là hoá đơn phải thu hoặc có ghi thuế GTGT. Tiền phạt: không, chỉ vào sổ S2b và báo cáo B02 |
| 6. Nếu khấu trừ, thuế suất đầu ra năm 2027 là 8% hay 10%? | Theo số chọn ở Sổ sách |
| 7. Doanh thu từ 1 tỷ đồng trở xuống được miễn thuế TNDN hay chịu 15%? | Theo số chọn ở Sổ sách |
| 8. Lương ghi vào chi phí tháng làm hay tháng trả? | Tháng trả |
| 9. Tiền chuyển nhầm mà không tìm được người gửi thì sau bao lâu được ghi là thu nhập khác? | Coi là còn nợ người gửi cho tới khi gắn được đúng mã hoặc trả lại |
| 10. Sổ S3b: tiền thuế nộp thừa kỳ trước có trừ vào số phải nộp kỳ này không? | Có trừ |

## Lương và bảo hiểm

| Câu hỏi | Máy đang làm |
|---|---|
| 11. Văn phòng thuộc vùng lương tối thiểu nào? | Vùng II (đặt ở `PAYROLL_REGION`). Vài xã ngoài trung tâm có thể là vùng III hoặc IV |
| 12. Thử việc nằm trong hợp đồng từ 3 tháng trở lên thì khấu trừ thuế 10% hay luỹ tiến? Nên ký hợp đồng thử việc riêng không? | Khấu trừ 10% |
| 13. Trả lương sau ngày nhân viên nghỉ: khấu trừ 10% trên tổng trước hay sau bảo hiểm? Bản cam kết 08 đã ký lúc còn làm có dùng được không? | 10% trên tổng trước bảo hiểm, không dùng bản cam kết cũ |
| 14. Người đang hưởng lương hưu: phần công ty phải trả thêm thay cho bảo hiểm ghi ở đâu? | Chỉ nhắc trên phiếu, kế toán gõ vào phụ cấp |
| 15. Nhân viên đã đóng bảo hiểm ở nơi khác thì công ty có phải nộp kinh phí công đoàn cho người đó không? | Không tính |

## Hoá đơn điện tử

| Câu hỏi | Máy đang làm |
|---|---|
| 16. Đã xuất hoá đơn mẫu 2, sang năm chuyển qua khấu trừ thì sửa hoá đơn cũ bằng mẫu nào? | Không cho sửa từ Console, báo làm trên trang của nhà cung cấp |
| 17. Hỏi Viettel: dòng "Điều chỉnh/Thay thế cho hoá đơn…" in ra ở đâu, và tra cứu một hoá đơn không tồn tại thì trả về gì? | Gửi dòng này trong phần ghi chú của hoá đơn. Mới thử với máy chủ giả, chưa thử với Viettel |

Hoá đơn đã gửi thì theo luật không huỷ được, chỉ điều chỉnh hoặc thay thế. Vì vậy hoá đơn thật đầu tiên phải mở PDF so từng dòng.
