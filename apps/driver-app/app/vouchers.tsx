import { H1, P, Screen, VoucherCenter, tr } from "@goan/mobile";
import { api } from "@/api";

export default function Vouchers() {
  return (
    <Screen back>
      <H1>{tr("Voucher")}</H1>
      <P muted>{tr("Voucher áp cho chuyến của khách. Bạn được tặng voucher thì chuyển cho khách quen bằng số điện thoại của họ.")}</P>
      <VoucherCenter api={api} />
    </Screen>
  );
}
