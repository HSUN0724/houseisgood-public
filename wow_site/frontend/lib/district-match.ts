/**
 * 首頁只有一個地點輸入框，這裡把使用者打的字對回後端認得的行政區名稱。
 * 例如「中山」→「中山區」、「台北市信義區」→「信義區」。
 */
export function matchDistrict(input: string, districts: string[]): string | null {
  const value = input.replace(/\s/g, "");
  if (!value) return null;

  const exact = districts.find((district) => district === value);
  if (exact) return exact;

  const bare = value.replace(/[區市]$/, "");
  const sameName = districts.filter(
    (district) => district.replace(/[區市]$/, "") === bare
  );
  if (sameName.length === 1) return sameName[0];

  const partial = districts.filter(
    (district) => district.includes(value) || value.includes(district)
  );
  return partial.length === 1 ? partial[0] : null;
}
