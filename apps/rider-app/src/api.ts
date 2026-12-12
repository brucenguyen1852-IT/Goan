import { createApi } from "@goan/mobile";

/** Mọi lời gọi của app khách đi qua /api/v1/rider/... (đăng nhập qua /api/v1/public/...). */
export const api = createApi("rider");
