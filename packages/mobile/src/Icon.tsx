import { Image, type ImageSourcePropType } from "react-native";
import { color as palette, scheme } from "./theme";

const LINES = {
  "alert-octagon": require("../assets/icons/alert-octagon.png"),
  "alert-triangle": require("../assets/icons/alert-triangle.png"),
  "apartment": require("../assets/icons/apartment.png"),
  "arrow-left": require("../assets/icons/arrow-left.png"),
  "bell": require("../assets/icons/bell.png"),
  "briefcase": require("../assets/icons/briefcase.png"),
  "calendar": require("../assets/icons/calendar.png"),
  "camera": require("../assets/icons/camera.png"),
  "car": require("../assets/icons/car.png"),
  "cart": require("../assets/icons/cart.png"),
  "charger": require("../assets/icons/charger.png"),
  "check": require("../assets/icons/check.png"),
  "check-circle": require("../assets/icons/check-circle.png"),
  "chevron-down": require("../assets/icons/chevron-down.png"),
  "chevron-right": require("../assets/icons/chevron-right.png"),
  "chevron-up": require("../assets/icons/chevron-up.png"),
  "clock": require("../assets/icons/clock.png"),
  "cloud": require("../assets/icons/cloud.png"),
  "cloud-moon": require("../assets/icons/cloud-moon.png"),
  "cloud-sun": require("../assets/icons/cloud-sun.png"),
  "coffee": require("../assets/icons/coffee.png"),
  "credit-card": require("../assets/icons/credit-card.png"),
  "crosshair": require("../assets/icons/crosshair.png"),
  "demand": require("../assets/icons/demand.png"),
  "device": require("../assets/icons/device.png"),
  "drizzle": require("../assets/icons/drizzle.png"),
  "file-text": require("../assets/icons/file-text.png"),
  "flag": require("../assets/icons/flag.png"),
  "fog": require("../assets/icons/fog.png"),
  "food": require("../assets/icons/food.png"),
  "gift": require("../assets/icons/gift.png"),
  "globe": require("../assets/icons/globe.png"),
  "gym": require("../assets/icons/gym.png"),
  "headset": require("../assets/icons/headset.png"),
  "heart": require("../assets/icons/heart.png"),
  "home": require("../assets/icons/home.png"),
  "hospital": require("../assets/icons/hospital.png"),
  "id-card": require("../assets/icons/id-card.png"),
  "image": require("../assets/icons/image.png"),
  "key": require("../assets/icons/key.png"),
  "list": require("../assets/icons/list.png"),
  "log-out": require("../assets/icons/log-out.png"),
  "mail": require("../assets/icons/mail.png"),
  "map-pin": require("../assets/icons/map-pin.png"),
  "medal": require("../assets/icons/medal.png"),
  "message-circle": require("../assets/icons/message-circle.png"),
  "mic": require("../assets/icons/mic.png"),
  "mic-off": require("../assets/icons/mic-off.png"),
  "moon": require("../assets/icons/moon.png"),
  "navigation": require("../assets/icons/navigation.png"),
  "party": require("../assets/icons/party.png"),
  "phone": require("../assets/icons/phone.png"),
  "phone-down": require("../assets/icons/phone-down.png"),
  "plane": require("../assets/icons/plane.png"),
  "power": require("../assets/icons/power.png"),
  "qr": require("../assets/icons/qr.png"),
  "rain": require("../assets/icons/rain.png"),
  "range": require("../assets/icons/range.png"),
  "rotate-ccw": require("../assets/icons/rotate-ccw.png"),
  "school": require("../assets/icons/school.png"),
  "search": require("../assets/icons/search.png"),
  "send": require("../assets/icons/send.png"),
  "share-2": require("../assets/icons/share-2.png"),
  "shield": require("../assets/icons/shield.png"),
  "sos": require("../assets/icons/sos.png"),
  "star": require("../assets/icons/star.png"),
  "star-solid": require("../assets/icons/star-solid.png"),
  "steering": require("../assets/icons/steering.png"),
  "storm": require("../assets/icons/storm.png"),
  "sun": require("../assets/icons/sun.png"),
  "tag": require("../assets/icons/tag.png"),
  "ticket": require("../assets/icons/ticket.png"),
  "user": require("../assets/icons/user.png"),
  "user-check": require("../assets/icons/user-check.png"),
  "user-plus": require("../assets/icons/user-plus.png"),
  "users": require("../assets/icons/users.png"),
  "wallet": require("../assets/icons/wallet.png"),
  "wind": require("../assets/icons/wind.png"),
  "x": require("../assets/icons/x.png"),
} satisfies Record<string, ImageSourcePropType>;

const FILLED = {
  "clock": require("../assets/icons/filled/clock.png"),
  "home": require("../assets/icons/filled/home.png"),
  "message-circle": require("../assets/icons/filled/message-circle.png"),
  "steering": require("../assets/icons/filled/steering.png"),
  "user": require("../assets/icons/filled/user.png"),
  "wallet": require("../assets/icons/filled/wallet.png"),
} satisfies Record<string, ImageSourcePropType>;

const OBJECTS = {
  "alert-triangle": require("../assets/icons/3d/alert-triangle.png"),
  "bell": require("../assets/icons/3d/bell.png"),
  "calendar": require("../assets/icons/3d/calendar.png"),
  "camera": require("../assets/icons/3d/camera.png"),
  "car": require("../assets/icons/3d/car.png"),
  "car-front": require("../assets/icons/3d/car-front.png"),
  "car-left": require("../assets/icons/3d/car-left.png"),
  "car-rear": require("../assets/icons/3d/car-rear.png"),
  "car-right": require("../assets/icons/3d/car-right.png"),
  "charger": require("../assets/icons/3d/charger.png"),
  "check-circle": require("../assets/icons/3d/check-circle.png"),
  "clock": require("../assets/icons/3d/clock.png"),
  "credit-card": require("../assets/icons/3d/credit-card.png"),
  "file-text": require("../assets/icons/3d/file-text.png"),
  "gauge": require("../assets/icons/3d/gauge.png"),
  "gift": require("../assets/icons/3d/gift.png"),
  "home": require("../assets/icons/3d/home.png"),
  "key": require("../assets/icons/3d/key.png"),
  "map-pin": require("../assets/icons/3d/map-pin.png"),
  "medal": require("../assets/icons/3d/medal.png"),
  "medal-diamond": require("../assets/icons/3d/medal-diamond.png"),
  "medal-member": require("../assets/icons/3d/medal-member.png"),
  "medal-silver": require("../assets/icons/3d/medal-silver.png"),
  "message-circle": require("../assets/icons/3d/message-circle.png"),
  "party": require("../assets/icons/3d/party.png"),
  "pickup": require("../assets/icons/3d/pickup.png"),
  "qr": require("../assets/icons/3d/qr.png"),
  "search": require("../assets/icons/3d/search.png"),
  "seat": require("../assets/icons/3d/seat.png"),
  "shield": require("../assets/icons/3d/shield.png"),
  "star-solid": require("../assets/icons/3d/star-solid.png"),
  "steering": require("../assets/icons/3d/steering.png"),
  "ticket": require("../assets/icons/3d/ticket.png"),
  "user-plus": require("../assets/icons/3d/user-plus.png"),
  "wallet": require("../assets/icons/3d/wallet.png"),
} satisfies Record<string, ImageSourcePropType>;

export type IconName = keyof typeof LINES | keyof typeof OBJECTS;
type Pictures = Partial<Record<string, ImageSourcePropType>>;

const TONES = {
  green: ["#1F9D62", "#46D08C"],
  gold: ["#F2A81B", "#FFC94F"],
  red: ["#D23A31", "#FF8A84"],
} as const;
const TONE_OF: Partial<Record<string, keyof typeof TONES>> = {
  "check-circle": "green", "star-solid": "gold",
  "sos": "red", "alert-octagon": "red", "alert-triangle": "red", "phone-down": "red", "mic-off": "red",
};

const OBJECT_FROM = 26;

export function Icon({ name, size = 22, color, mono, filled, style }: { name: IconName; size?: number; color?: string; mono?: boolean; filled?: boolean; style?: object }) {
  const object = color || mono || size < OBJECT_FROM ? undefined : (OBJECTS as Pictures)[name];
  const line = (filled ? (FILLED as Pictures)[name] : undefined) ?? (LINES as Pictures)[name] ?? LINES.medal;
  const tone = mono ? undefined : TONE_OF[name];
  const tint = color ?? (tone ? TONES[tone][scheme() === "dark" ? 1 : 0] : palette.text);
  const draw = Math.round(size * (object ? 1.22 : 1.12));
  return (
    <Image source={object ?? line} fadeDuration={0} resizeMode="contain"
      accessible={false} accessibilityElementsHidden importantForAccessibility="no"
      style={[{ width: draw, height: draw, margin: (size - draw) / 2 }, object ? null : { tintColor: tint }, style]} />
  );
}
