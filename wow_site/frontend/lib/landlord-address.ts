// API 仍只接收行政區之後的完整地址；無法確定拆分時保留原文。
export const addressFields = [
  { key: "road", label: "路／街", suffix: "", required: true },
  { key: "section", label: "段", suffix: "段", required: false },
  { key: "lane", label: "巷", suffix: "巷", required: false },
  { key: "alley", label: "弄", suffix: "弄", required: false },
  { key: "number", label: "號", suffix: "號", required: true },
  { key: "floor", label: "樓", suffix: "樓", required: false },
  { key: "room", label: "室", suffix: "室", required: false },
] as const;
export type AddressParts = Record<typeof addressFields[number]["key"], string>;
export const emptyAddress = (): AddressParts => ({ road: "", section: "", lane: "", alley: "", number: "", floor: "", room: "" });
export function joinAddress(parts: AddressParts): string {
  return addressFields.map(({ key, suffix }) => {
    const value = parts[key].trim();
    return value ? value + (suffix && !value.endsWith(suffix) ? suffix : "") : "";
  }).join("");
}
export function splitAddress(address: string): AddressParts | null {
  // 僅接受能完整、無損重組的常見格式；不猜測村里或特殊門牌。
  const match = address.match(/^(.+?[路街])(?:([^段巷弄號樓室]+)段)?(?:([^段巷弄號樓室]+)巷)?(?:([^段巷弄號樓室]+)弄)?([^段巷弄號樓室]+)號(?:([^段巷弄號樓室]+)樓)?(?:([^段巷弄號樓室]+)室)?$/);
  if (!match) return null;
  const parts = Object.fromEntries(addressFields.map(({ key }, index) => [key, match[index + 1] ?? ""])) as AddressParts;
  return joinAddress(parts) === address ? parts : null;
}
