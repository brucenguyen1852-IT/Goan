export const DEMO = process.env.EXPO_PUBLIC_DEMO === "1";

export const DEMO_START = { lat: 16.0680, lng: 108.2242, name: "Chợ Hàn", address: "Bạch Đằng, Hải Châu 1, Hải Châu, Đà Nẵng" };

export const DRIVER_DEMO_START = { lat: 16.0583, lng: 108.2235 };

export const CITY_CENTER = { lat: 16.0544, lng: 108.2022 };

export const SIM = DEMO || process.env.EXPO_PUBLIC_SIM === "1";
