/**
 * Bộ biểu tượng GoAn: tranh màu viền đậm. Bản gốc vectơ ở `assets/icons/svg`; app dùng tệp PNG kết xuất
 * từ đó (144px) vì máy Android yếu vẽ vài chục hình vectơ một màn là khựng.
 *  - `<tên>.png`       hình màu, dùng mặc định.
 *  - `<tên>-on.png`    bản đặc màu xanh đen cho mục đang chọn (`solid`).
 *  - `<tên>-mono.png`  bản một màu, cắt từ chính hình màu, cho nút nền màu cổ vịt, cam, đỏ: hình màu đặt
 *    lên đó là rối. Dùng khi có `mono`, hoặc `color` là trắng hay màu tắt.
 *  - `<tên>-lg.png`    bản 264px, tự dùng khi vẽ từ cỡ 40 trở lên.
 *  - `…-dk.png`        bản cho chế độ tối, tự chọn theo `scheme()`.
 *
 * Các màu khác truyền vào `color` không nhuộm lại hình: hình đã mang màu riêng.
 */
import { Image, type ImageSourcePropType } from "react-native";
import { color as palette, scheme } from "./theme";

const PICTURES = {
  "alert-octagon": require("../assets/icons/alert-octagon.png"),
  "alert-triangle": require("../assets/icons/alert-triangle.png"),
  "arrow-left": require("../assets/icons/arrow-left.png"),
  "bell": require("../assets/icons/bell.png"),
  "briefcase": require("../assets/icons/briefcase.png"),
  "calendar": require("../assets/icons/calendar.png"),
  "camera": require("../assets/icons/camera.png"),
  "car": require("../assets/icons/car.png"),
  "check": require("../assets/icons/check.png"),
  "check-circle": require("../assets/icons/check-circle.png"),
  "chevron-down": require("../assets/icons/chevron-down.png"),
  "chevron-right": require("../assets/icons/chevron-right.png"),
  "chevron-up": require("../assets/icons/chevron-up.png"),
  "clock": require("../assets/icons/clock.png"),
  "cloud": require("../assets/icons/cloud.png"),
  "cloud-moon": require("../assets/icons/cloud-moon.png"),
  "cloud-sun": require("../assets/icons/cloud-sun.png"),
  "credit-card": require("../assets/icons/credit-card.png"),
  "crosshair": require("../assets/icons/crosshair.png"),
  "demand": require("../assets/icons/demand.png"),
  "device": require("../assets/icons/device.png"),
  "drizzle": require("../assets/icons/drizzle.png"),
  "file-text": require("../assets/icons/file-text.png"),
  "flag": require("../assets/icons/flag.png"),
  "fog": require("../assets/icons/fog.png"),
  "gift": require("../assets/icons/gift.png"),
  "globe": require("../assets/icons/globe.png"),
  "headset": require("../assets/icons/headset.png"),
  "heart": require("../assets/icons/heart.png"),
  "home": require("../assets/icons/home.png"),
  "image": require("../assets/icons/image.png"),
  "list": require("../assets/icons/list.png"),
  "log-out": require("../assets/icons/log-out.png"),
  "map-pin": require("../assets/icons/map-pin.png"),
  "medal": require("../assets/icons/medal.png"),
  "medal-member": require("../assets/icons/medal-member.png"),
  "medal-silver": require("../assets/icons/medal-silver.png"),
  "medal-diamond": require("../assets/icons/medal-diamond.png"),
  "message-circle": require("../assets/icons/message-circle.png"),
  "mic": require("../assets/icons/mic.png"),
  "mic-off": require("../assets/icons/mic-off.png"),
  "moon": require("../assets/icons/moon.png"),
  "navigation": require("../assets/icons/navigation.png"),
  "phone": require("../assets/icons/phone.png"),
  "phone-down": require("../assets/icons/phone-down.png"),
  "power": require("../assets/icons/power.png"),
  "rain": require("../assets/icons/rain.png"),
  "range": require("../assets/icons/range.png"),
  "rotate-ccw": require("../assets/icons/rotate-ccw.png"),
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

export type IconName = keyof typeof PICTURES;
export const ICON_NAMES = Object.keys(PICTURES) as IconName[];

const SOLIDS: Partial<Record<IconName, ImageSourcePropType>> = {
  "clock": require("../assets/icons/clock-on.png"),
  "home": require("../assets/icons/home-on.png"),
  "message-circle": require("../assets/icons/message-circle-on.png"),
  "steering": require("../assets/icons/steering-on.png"),
  "user": require("../assets/icons/user-on.png"),
  "wallet": require("../assets/icons/wallet-on.png"),
};

const MONOS: Partial<Record<IconName, ImageSourcePropType>> = {
  "arrow-left": require("../assets/icons/arrow-left-mono.png"),
  "camera": require("../assets/icons/camera-mono.png"),
  "car": require("../assets/icons/car-mono.png"),
  "check": require("../assets/icons/check-mono.png"),
  "chevron-down": require("../assets/icons/chevron-down-mono.png"),
  "chevron-right": require("../assets/icons/chevron-right-mono.png"),
  "chevron-up": require("../assets/icons/chevron-up-mono.png"),
  "demand": require("../assets/icons/demand-mono.png"),
  "home": require("../assets/icons/home-mono.png"),
  "mic": require("../assets/icons/mic-mono.png"),
  "mic-off": require("../assets/icons/mic-off-mono.png"),
  "phone-down": require("../assets/icons/phone-down-mono.png"),
  "phone": require("../assets/icons/phone-mono.png"),
  "rotate-ccw": require("../assets/icons/rotate-ccw-mono.png"),
  "send": require("../assets/icons/send-mono.png"),
  "star": require("../assets/icons/star-mono.png"),
  "star-solid": require("../assets/icons/star-solid-mono.png"),
  "steering": require("../assets/icons/steering-on-mono.png"),
  "user": require("../assets/icons/user-mono.png"),
  "x": require("../assets/icons/x-mono.png"),
};

/** Bản lớn cho hình minh hoạ: ô dịch vụ, thẻ, màn trống. */
const LARGE: Partial<Record<IconName, ImageSourcePropType>> = {
  "calendar": require("../assets/icons/calendar-lg.png"),
  "car": require("../assets/icons/car-lg.png"),
  "file-text": require("../assets/icons/file-text-lg.png"),
  "gift": require("../assets/icons/gift-lg.png"),
  "list": require("../assets/icons/list-lg.png"),
  "medal": require("../assets/icons/medal-lg.png"),
  "medal-member": require("../assets/icons/medal-member-lg.png"),
  "medal-silver": require("../assets/icons/medal-silver-lg.png"),
  "medal-diamond": require("../assets/icons/medal-diamond-lg.png"),
  "message-circle": require("../assets/icons/message-circle-lg.png"),
  "search": require("../assets/icons/search-lg.png"),
  "shield": require("../assets/icons/shield-lg.png"),
  "steering": require("../assets/icons/steering-lg.png"),
  "ticket": require("../assets/icons/ticket-lg.png"),
  "users": require("../assets/icons/users-lg.png"),
  "wallet": require("../assets/icons/wallet-lg.png"),
};

/** Bản đêm của hình có mảng xanh đen: trên nền tối mảng ấy mất hút nên đổi sang xám bạc. */
const NIGHT: Record<string, ImageSourcePropType> = {
  "alert-octagon": require("../assets/icons/alert-octagon-dk.png"),
  "alert-triangle": require("../assets/icons/alert-triangle-dk.png"),
  "bell": require("../assets/icons/bell-dk.png"),
  "briefcase": require("../assets/icons/briefcase-dk.png"),
  "calendar": require("../assets/icons/calendar-dk.png"),
  "calendar-lg": require("../assets/icons/calendar-lg-dk.png"),
  "camera": require("../assets/icons/camera-dk.png"),
  "car": require("../assets/icons/car-dk.png"),
  "car-lg": require("../assets/icons/car-lg-dk.png"),
  "check-circle": require("../assets/icons/check-circle-dk.png"),
  "clock": require("../assets/icons/clock-dk.png"),
  "clock-on": require("../assets/icons/clock-on-dk.png"),
  "credit-card": require("../assets/icons/credit-card-dk.png"),
  "crosshair": require("../assets/icons/crosshair-dk.png"),
  "demand": require("../assets/icons/demand-dk.png"),
  "device": require("../assets/icons/device-dk.png"),
  "file-text": require("../assets/icons/file-text-dk.png"),
  "file-text-lg": require("../assets/icons/file-text-lg-dk.png"),
  "flag": require("../assets/icons/flag-dk.png"),
  "gift": require("../assets/icons/gift-dk.png"),
  "gift-lg": require("../assets/icons/gift-lg-dk.png"),
  "globe": require("../assets/icons/globe-dk.png"),
  "headset": require("../assets/icons/headset-dk.png"),
  "home": require("../assets/icons/home-dk.png"),
  "home-on": require("../assets/icons/home-on-dk.png"),
  "image": require("../assets/icons/image-dk.png"),
  "list": require("../assets/icons/list-dk.png"),
  "list-lg": require("../assets/icons/list-lg-dk.png"),
  "log-out": require("../assets/icons/log-out-dk.png"),
  "medal": require("../assets/icons/medal-dk.png"),
  "medal-lg": require("../assets/icons/medal-lg-dk.png"),
  "medal-member": require("../assets/icons/medal-member-dk.png"),
  "medal-member-lg": require("../assets/icons/medal-member-lg-dk.png"),
  "medal-silver": require("../assets/icons/medal-silver-dk.png"),
  "medal-silver-lg": require("../assets/icons/medal-silver-lg-dk.png"),
  "medal-diamond": require("../assets/icons/medal-diamond-dk.png"),
  "medal-diamond-lg": require("../assets/icons/medal-diamond-lg-dk.png"),
  "message-circle-on": require("../assets/icons/message-circle-on-dk.png"),
  "phone": require("../assets/icons/phone-dk.png"),
  "power": require("../assets/icons/power-dk.png"),
  "share-2": require("../assets/icons/share-2-dk.png"),
  "shield": require("../assets/icons/shield-dk.png"),
  "shield-lg": require("../assets/icons/shield-lg-dk.png"),
  "sos": require("../assets/icons/sos-dk.png"),
  "steering-on": require("../assets/icons/steering-on-dk.png"),
  "user-check": require("../assets/icons/user-check-dk.png"),
  "user-on": require("../assets/icons/user-on-dk.png"),
  "user-plus": require("../assets/icons/user-plus-dk.png"),
  "users": require("../assets/icons/users-dk.png"),
  "users-lg": require("../assets/icons/users-lg-dk.png"),
  "wallet": require("../assets/icons/wallet-dk.png"),
  "wallet-lg": require("../assets/icons/wallet-lg-dk.png"),
  "wallet-on": require("../assets/icons/wallet-on-dk.png"),
};

function pick(name: IconName, solid?: boolean, large?: boolean): ImageSourcePropType {
  const night = scheme() === "dark";
  if (solid && SOLIDS[name]) return (night ? NIGHT[`${name}-on`] : undefined) ?? SOLIDS[name]!;
  if (large && LARGE[name]) return (night ? NIGHT[`${name}-lg`] : undefined) ?? LARGE[name]!;
  return (night ? NIGHT[name] : undefined) ?? PICTURES[name];
}

export function Icon({ name, size = 22, color, solid, mono, style }: {
  name: IconName; size?: number; color?: string;
  /** Bản cho mục đang chọn. Hình chưa có bản này thì dùng hình màu. */ solid?: boolean;
  /** Một màu theo `color`, cho nút nền màu. */ mono?: boolean;
  style?: object;
}) {
  const flat = mono || (!!color && color !== palette.text && (color === palette.disabled || /^#fff(fff)?$/i.test(color)));
  const cut = flat ? MONOS[name] : undefined;
  // Hình màu có viền và khoảng thở nên vẽ to hơn khung một chút; phần dôi ra không đẩy bố cục.
  const draw = cut ? size : Math.round(size * 1.18);
  const pull = (size - draw) / 2;
  return (
    <Image source={cut ?? pick(name, solid, size >= 40)} fadeDuration={0} resizeMode="contain"
      accessible={false} accessibilityElementsHidden importantForAccessibility="no"
      style={[{ width: draw, height: draw, margin: pull }, cut ? { tintColor: color ?? palette.text } : null, style]} />
  );
}
