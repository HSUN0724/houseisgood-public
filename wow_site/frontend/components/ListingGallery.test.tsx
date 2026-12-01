import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ListingGallery, type GalleryImage } from "./ListingGallery";

function images(count: number): GalleryImage[] {
  return Array.from({ length: count }, (_, index) => ({
    position: index + 1,
    url: `https://example.com/${index + 1}.jpg`,
    alt: `房屋照片 ${index + 1}`,
  }));
}

describe("ListingGallery", () => {
  it("renders a single photo without a more link", () => {
    render(<ListingGallery images={images(1)} onOpen={vi.fn()} />);

    expect(screen.getAllByRole("button", { name: /放大預覽/ })).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "查看全部" })).toBeNull();
  });

  it("renders two photos side by side", () => {
    render(<ListingGallery images={images(2)} onOpen={vi.fn()} />);

    expect(screen.getAllByRole("button", { name: /放大預覽/ })).toHaveLength(2);
  });

  it("shows the hidden count and opens the first hidden photo", async () => {
    const onOpen = vi.fn();
    const user = userEvent.setup();
    render(<ListingGallery images={images(6)} onOpen={onOpen} />);

    expect(screen.getAllByRole("button", { name: /放大預覽/ })).toHaveLength(5);
    expect(screen.getByText("+1")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "查看全部" }));
    expect(onOpen).toHaveBeenCalledWith(5);
  });

  it("opens the clicked photo by gallery index", async () => {
    const onOpen = vi.fn();
    const user = userEvent.setup();
    render(<ListingGallery images={images(5)} onOpen={onOpen} />);

    await user.click(
      screen.getByRole("button", { name: "放大預覽：第 3 張照片" })
    );
    expect(onOpen).toHaveBeenCalledWith(2);
  });
});
