import { loadData } from "@/lib/data";
import Site from "@/components/Site";

export default function Page() {
  const { recording, scenario, bench } = loadData();
  return <Site recording={recording} scenario={scenario} bench={bench} />;
}
