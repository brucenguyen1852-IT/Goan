import { EmailLogin } from "@goan/mobile";
import { api } from "@/api";

export default function Email() {
  return <EmailLogin api={api} role="driver" />;
}
