import { describe, expect, it } from "vitest";
import { emptyAddress, joinAddress, splitAddress } from "./landlord-address";

describe("landlord address: lossless API string", () => {
  it.each(["民生東路五段120號", "信義路四段二十之三巷5弄120之1號地下1樓A室", "忠孝東路一段1-2號3樓之1室", "測試街1號"])("round trips %s", (address) => {
    expect(splitAddress(address)).not.toBeNull();
    expect(joinAddress(splitAddress(address)!)).toBe(address);
  });
  it.each(["特殊地址原文不可遺失", "大安路1號頂樓加蓋", "和平里二鄰12號", "某路1號之2"])("does not guess %s", (address) => {
    expect(splitAddress(address)).toBeNull();
  });
  it("accepts suffixes without duplicating them", () => {
    expect(joinAddress({ ...emptyAddress(), road: "民生東路", section: "五段", lane: "二十之三", number: "120之1號" })).toBe("民生東路五段二十之三巷120之1號");
  });
});
