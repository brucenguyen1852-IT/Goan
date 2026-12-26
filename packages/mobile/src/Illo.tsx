/** Minh hoạ GoAn. Hình vẽ nằm ở `illoArt.ts`; ở đây chọn bảng màu theo sáng/tối rồi vẽ. */
import { useMemo } from "react";
import { SvgXml } from "react-native-svg";
import { illoPalette, illoXml, type IlloName } from "./illoArt";
import { color, scheme } from "./theme";

export type { IlloName };

/** `on`: màu nền phía sau hình (mặc định nền thẻ), để khe tách giữa các vật liền với nền. */
export function Illo({ name, size = 48, on = color.paper }: { name: IlloName; size?: number; on?: string }) {
  const dark = scheme() === "dark";
  const xml = useMemo(() => illoXml(name, illoPalette(dark, on)), [name, dark, on]);
  return <SvgXml xml={xml} width={size} height={size} accessible={false} />;
}
