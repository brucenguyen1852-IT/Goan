import { Image, type ImageSourcePropType } from "react-native";
import { color as palette, scheme } from "./theme";

const GLYPHS = {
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
  "list": require("../assets/icons/list.png"),
  "log-out": require("../assets/icons/log-out.png"),
  "mail": require("../assets/icons/mail.png"),
  "map-pin": require("../assets/icons/map-pin.png"),
  "message-circle": require("../assets/icons/message-circle.png"),
  "mic": require("../assets/icons/mic.png"),
  "mic-off": require("../assets/icons/mic-off.png"),
  "moon": require("../assets/icons/moon.png"),
  "navigation": require("../assets/icons/navigation.png"),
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

const SOLID_ART = {
  "alert-triangle": require("../assets/icons/3d/alert-triangle.png"),
  "calendar": require("../assets/icons/3d/calendar.png"),
  "camera": require("../assets/icons/3d/camera.png"),
  "car": require("../assets/icons/3d/car.png"),
  "car-front": require("../assets/icons/3d/car-front.png"),
  "car-left": require("../assets/icons/3d/car-left.png"),
  "car-rear": require("../assets/icons/3d/car-rear.png"),
  "car-right": require("../assets/icons/3d/car-right.png"),
  "clock": require("../assets/icons/3d/clock.png"),
  "credit-card": require("../assets/icons/3d/credit-card.png"),
  "file-text": require("../assets/icons/3d/file-text.png"),
  "gauge": require("../assets/icons/3d/gauge.png"),
  "gift": require("../assets/icons/3d/gift.png"),
  "home": require("../assets/icons/3d/home.png"),
  "list": require("../assets/icons/3d/list.png"),
  "medal": require("../assets/icons/3d/medal.png"),
  "medal-diamond": require("../assets/icons/3d/medal-diamond.png"),
  "medal-member": require("../assets/icons/3d/medal-member.png"),
  "medal-silver": require("../assets/icons/3d/medal-silver.png"),
  "message-circle": require("../assets/icons/3d/message-circle.png"),
  "qr": require("../assets/icons/3d/qr.png"),
  "search": require("../assets/icons/3d/search.png"),
  "seat": require("../assets/icons/3d/seat.png"),
  "shield": require("../assets/icons/3d/shield.png"),
  "star-solid": require("../assets/icons/3d/star-solid.png"),
  "steering": require("../assets/icons/3d/steering.png"),
  "steering-dk": require("../assets/icons/3d/steering-dk.png"),
  "ticket": require("../assets/icons/3d/ticket.png"),
  "user-plus": require("../assets/icons/3d/user-plus.png"),
  "users": require("../assets/icons/3d/users.png"),
  "wallet": require("../assets/icons/3d/wallet.png"),
} satisfies Record<string, ImageSourcePropType>;

type Glyph = keyof typeof GLYPHS;
export type IconName = Glyph | Exclude<keyof typeof SOLID_ART, "steering-dk">;

const TONES = {
  blue: ["#1770B6", "#5DB2F7"],
  orange: ["#F87121", "#FB8A45"],
  green: ["#1F9D62", "#46D08C"],
  gold: ["#F2A81B", "#FFC94F"],
  pink: ["#E0486A", "#FF7C98"],
  brown: ["#9A6432", "#DCA469"],
  red: ["#D23A31", "#FF8A84"],
  grey: ["#7C97AF", "#9FB8CF"],
} as const;
const TONE_OF: Partial<Record<string, keyof typeof TONES>> = {
  "home": "blue", "user": "blue", "car": "blue", "steering": "blue", "clock": "blue", "calendar": "blue", "message-circle": "blue", "credit-card": "blue", "headset": "blue", "globe": "blue", "crosshair": "blue", "navigation": "blue", "search": "blue", "file-text": "blue", "user-check": "blue", "mail": "blue", "id-card": "blue", "device": "blue", "cloud-moon": "blue", "rain": "blue", "drizzle": "blue", "storm": "blue", "send": "blue", "share-2": "blue", "camera": "blue", "image": "blue", "demand": "blue", "qr": "blue", "user-plus": "blue", "apartment": "blue", "school": "blue", "plane": "blue",
  "map-pin": "orange", "ticket": "orange", "tag": "orange", "gift": "orange", "users": "orange", "range": "orange", "flag": "orange", "bell": "orange", "mic": "orange", "food": "orange", "cart": "orange",
  "wallet": "green", "shield": "green", "phone": "green", "rotate-ccw": "green", "check-circle": "green", "gym": "green",
  "star-solid": "gold", "sun": "gold", "moon": "gold", "cloud-sun": "gold",
  "heart": "pink",
  "briefcase": "brown", "coffee": "brown",
  "sos": "red", "hospital": "red", "alert-octagon": "red", "alert-triangle": "red", "phone-down": "red", "mic-off": "red",
  "cloud": "grey", "fog": "grey", "wind": "grey",
};

const ART_FROM = 26;

function art(name: IconName, size: number): ImageSourcePropType | undefined {
  if (size < ART_FROM && name in GLYPHS) return undefined;
  const dark = scheme() === "dark" ? `${name}-dk` : name;
  return (SOLID_ART as Record<string, ImageSourcePropType>)[dark] ?? (SOLID_ART as Record<string, ImageSourcePropType>)[name];
}

export function Icon({ name, size = 22, color, mono, style }: { name: IconName; size?: number; color?: string; mono?: boolean; style?: object }) {
  const picture = color || mono ? undefined : art(name, size);
  const tone = TONE_OF[name];
  const tint = color ?? (tone && !mono ? TONES[tone][scheme() === "dark" ? 1 : 0] : palette.text);
  const draw = Math.round(size * (picture ? 1.22 : mono ? 1.1 : 1.21));
  return (
    <Image source={picture ?? GLYPHS[name as Glyph] ?? SOLID_ART.medal} fadeDuration={0} resizeMode="contain"
      accessible={false} accessibilityElementsHidden importantForAccessibility="no"
      style={[{ width: draw, height: draw, margin: (size - draw) / 2 }, picture ? null : { tintColor: tint }, style]} />
  );
}
