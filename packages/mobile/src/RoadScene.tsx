/**
 * Cảnh đầu trang chủ app khách: cả dịch vụ trong một hình. Phố đêm bên trái, tài xế GoAn cầm lái,
 * chủ xe ngồi sau, đèn pha chiếu tới ngôi nhà còn sáng cửa sổ. Trời navy và đường xanh là hai mảng
 * của logo; nền cùng màu với khối chứa nên không thấy mép.
 */
import Svg, { Circle, G, Path, Rect } from "react-native-svg";

const NAVY = "#13386B", FAR = "#1C4884", GLASS = "#A9C3E2", LAMP = "#FFB81C", GREEN = "#1C8A44";

export function RoadScene({ width }: { width: number }) {
  return (
    <Svg width={width} height={(width * 132) / 390} viewBox="0 0 390 132" accessibilityElementsHidden importantForAccessibility="no">
      <Path d="M0 98V52h26V34h34v26h20V44h30v54zM226 98V66h22V50h28v48z" fill={FAR} />
      <Path d="M8 62h7v7H8zM36 44h7v7h-7zM36 58h7v7h-7zM47 58h7v7h-7zM88 54h6v7h-6zM98 68h6v7h-6zM256 60h6v7h-6z" fill={LAMP} opacity={0.75} />
      {/* Nhà */}
      <Path d="M306 98V60l28-22 28 22v38z" fill="#FFFFFF" />
      <Path d="M298 62 334 32l36 30-5 6-31-25.5L303 68z" fill="#3DB168" />
      <Path d="M326 98V74h16v24z" fill={GREEN} />
      <Path d="M312 70h9v10h-9zM347 70h9v10h-9z" fill={LAMP} />
      <Circle cx={375} cy={82} r={11} fill="#2B8E52" /><Rect x={373} y={88} width={4} height={10} fill="#16733A" />
      <Rect x={0} y={97} width={390} height={35} fill={GREEN} />
      <Path d="M-6 114H396" stroke="#FFFFFF" strokeWidth={3} strokeDasharray="18 14" opacity={0.85} />
      {/* Xe: đuôi trái, đầu phải */}
      <Path d="M236 80 306 66v32H238z" fill={LAMP} opacity={0.3} />
      <Path d="M112 94V80c0-6 3-9 9-10l17-2.5 14-15.5c4-4.5 8-6 14-6h26c6 0 10 1.5 14 6l14 15 13 3c7 1.6 11 5 11 12v12z" fill="#FFFFFF" />
      <Path d="M146 68l11-12c2.5-2.8 5-4 9-4h9v16zM181 52h11c4 0 6.5 1 9 3.8L212 68h-31z" fill={GLASS} />
      <G>
        <Path d="M156 68c.4-4 2.8-6.2 6.5-6.2S168.6 64 169 68z" fill={NAVY} /><Circle cx={162.5} cy={58.5} r={4} fill="#F3C7A0" />
        <Path d="M187 68c.4-4 2.8-6.2 6.5-6.2s6.1 2.2 6.5 6.2z" fill={GREEN} /><Circle cx={193.5} cy={58.5} r={4} fill="#F3C7A0" /><Path d="M189 57.5a4.6 4.6 0 0 1 9 0h2.5v1.5H189z" fill={GREEN} />
      </G>
      <Path d="M112 82h132v12H112z" fill="#D5E0EC" />
      <Path d="M236 76h8v7h-10z" fill={LAMP} /><Path d="M112 76h6v7h-6z" fill="#E5533D" />
      <Path d="M172 74h7" stroke={NAVY} strokeWidth={2} />
      {[140, 216].map((x) => <G key={x}><Circle cx={x} cy={95} r={11} fill="#0C2749" /><Circle cx={x} cy={95} r={4.5} fill="#D5E0EC" /></G>)}
    </Svg>
  );
}
