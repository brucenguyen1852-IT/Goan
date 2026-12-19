/**
 * Minh hoạ có khối của GoAn. Hình vẽ nằm ở `illoArt.ts` (SVG thuần, xem trước được trong trình
 * duyệt); ở đây chỉ gắn id riêng cho từng hình rồi vẽ bằng react-native-svg.
 */
import { useId, useMemo } from "react";
import { SvgXml } from "react-native-svg";
import { illoXml, type IlloName } from "./illoArt";

export type { IlloName };

export function Illo({ name, size = 48 }: { name: IlloName; size?: number }) {
  const id = "i" + useId().replace(/[^a-zA-Z0-9]/g, "");
  const xml = useMemo(() => illoXml(name, id), [name, id]);
  return <SvgXml xml={xml} width={size} height={size} accessible={false} />;
}
