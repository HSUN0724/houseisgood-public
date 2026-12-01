import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { RoomSelect } from "./FilterButtons";
import { initialForm, toCriteria, type Form } from "@/lib/search-form";

function Harness({ onSearch }: { onSearch: (criteria: unknown) => void }) {
  // 格局只在勾了整層住家時才送出。
  const [form, setForm] = useState<Form>({ ...initialForm, types: [1] });
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        onSearch(toCriteria(form, 1));
      }}
    >
      {(
        [
          ["臥室", "bedrooms", "房"],
          ["客廳", "living_rooms", "廳"],
          ["衛浴", "bathrooms", "衛"],
        ] as const
      ).map(([label, key, unit]) => (
        <RoomSelect
          key={key}
          label={label}
          unit={unit}
          value={form[key]}
          onChange={(value) =>
            setForm((current) => ({ ...current, [key]: value }))
          }
        />
      ))}
      <button type="submit">搜尋</button>
    </form>
  );
}

test("all three room filters default to 不限 and do not block searching", async () => {
  const user = userEvent.setup(),
    onSearch = vi.fn();
  render(<Harness onSearch={onSearch} />);

  const selects = screen.getAllByRole("combobox") as HTMLSelectElement[];
  expect(selects).toHaveLength(3);
  for (const select of selects) expect(select.value).toBe("");

  await user.click(screen.getByRole("button", { name: "搜尋" }));
  expect(onSearch).toHaveBeenLastCalledWith(
    expect.objectContaining({
      bedrooms: null,
      living_rooms: null,
      bathrooms: null,
    })
  );
});

test("selected quantities filter normally and 不限 clears the filter", async () => {
  const user = userEvent.setup(),
    onSearch = vi.fn();
  render(<Harness onSearch={onSearch} />);

  await user.selectOptions(
    screen.getByRole("combobox", { name: "臥室至少數量" }),
    "2"
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "客廳至少數量" }),
    "1"
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "衛浴至少數量" }),
    "5"
  );

  await user.click(screen.getByRole("button", { name: "搜尋" }));
  expect(onSearch).toHaveBeenLastCalledWith(
    expect.objectContaining({ bedrooms: 2, living_rooms: 1, bathrooms: 5 })
  );

  await user.selectOptions(
    screen.getByRole("combobox", { name: "客廳至少數量" }),
    ""
  );
  await user.click(screen.getByRole("button", { name: "搜尋" }));
  expect(onSearch).toHaveBeenLastCalledWith(
    expect.objectContaining({ bedrooms: 2, living_rooms: null, bathrooms: 5 })
  );
});
