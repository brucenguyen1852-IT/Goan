import { SecurityScreen } from "@goan/mobile";
import { api } from "@/api";

export default function Security() {
  return <SecurityScreen api={api} role="driver" />;
}
