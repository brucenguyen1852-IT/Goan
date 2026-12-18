/**
 * Chế độ demo (EXPO_PUBLIC_DEMO=1): thị trường đầu tiên là Đà Nẵng.
 * Khách đứng ở Chợ Hàn; tài xế demo chờ ở Công viên APEC (~1,1 km) để thấy xe chạy tới khi giả lập.
 * Vị trí là giả lập vì trình duyệt điện thoại chỉ cho lấy GPS trên HTTPS.
 */
export const DEMO = process.env.EXPO_PUBLIC_DEMO === "1";

export const DEMO_START = { lat: 16.0680, lng: 108.2242, name: "Chợ Hàn", address: "Bạch Đằng, Hải Châu 1, Hải Châu, Đà Nẵng" };

export const DRIVER_DEMO_START = { lat: 16.0583, lng: 108.2235 };

/** Tâm bản đồ mặc định khi chưa biết vị trí: trung tâm Đà Nẵng. */
export const CITY_CENTER = { lat: 16.0544, lng: 108.2022 };

/**
 * Nút "giả lập chạy xe" cho tài xế khi thử một mình (EXPO_PUBLIC_SIM=1). Khác DEMO: vị trí vẫn là GPS thật
 * của điện thoại; chỉ khi bấm giả lập, xe mới chạy theo đường bộ tới điểm đón / điểm đến.
 */
export const SIM = DEMO || process.env.EXPO_PUBLIC_SIM === "1";
