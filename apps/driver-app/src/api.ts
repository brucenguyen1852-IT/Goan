import { createApi } from "@goan/mobile";

/** Mọi lời gọi của app tài xế đi qua /api/v1/driver/... (đăng nhập qua /api/v1/public/...). */
export const api = createApi("driver");
