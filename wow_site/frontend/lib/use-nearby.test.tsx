import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Facility, NearbyQuery } from "@/lib/nearby";
import { useNearbyFacilities } from "@/lib/use-nearby";

const center = { lat: 25.03, lng: 121.54 };

function facility(id: string): Facility {
  return {
    id,
    name: `facility-${id}`,
    type: "餐廳",
    latitude: 25.031,
    longitude: 121.54,
    distance: 120,
  };
}

function setup(
  fetcher: (query: NearbyQuery) => Promise<Facility[]>,
  listingId = 1
) {
  return renderHook(
    ({ id }: { id: number }) =>
      useNearbyFacilities({ listingId: id, center, fetcher }),
    { initialProps: { id: listingId } }
  );
}

function setupWithRefresh(
  fetcher: (query: NearbyQuery) => Promise<Facility[]>,
  listingId: number
) {
  return renderHook(
    ({ id }: { id: number }) =>
      useNearbyFacilities({
        listingId: id,
        center,
        fetcher,
        autoRefreshMs: 300_000,
      }),
    { initialProps: { id: listingId } }
  );
}

describe("useNearbyFacilities", () => {
  it("does not query until a category is chosen", () => {
    const fetcher = vi.fn(async () => [facility("a")]);
    const { result } = setup(fetcher);

    expect(fetcher).not.toHaveBeenCalled();
    expect(result.current.category).toBeNull();
    expect(result.current.radius).toBe(1000);
    expect(result.current.facilities).toEqual([]);
  });

  it("queries once per category and reuses the in-memory cache", async () => {
    const fetcher = vi.fn(async () => [facility("a")]);
    const { result } = setup(fetcher);

    await act(async () => {
      result.current.selectCategory("restaurant");
    });
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(fetcher).toHaveBeenCalledWith({
      center,
      radius: 1000,
      category: "restaurant",
      force: undefined,
    });
    expect(result.current.loading).toBe(false);
    expect(result.current.facilities).toHaveLength(1);

    await act(async () => {
      result.current.selectCategory("gym");
    });
    expect(fetcher).toHaveBeenCalledTimes(2);

    await act(async () => {
      result.current.selectCategory("restaurant");
    });
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(result.current.category).toBe("restaurant");
    expect(result.current.facilities).toHaveLength(1);
  });

  it("changes radius without querying, then uses it for the next category", async () => {
    const fetcher = vi.fn(async () => [facility("a")]);
    const { result } = setup(fetcher);

    await act(async () => {
      result.current.setRadius(500);
    });
    expect(fetcher).not.toHaveBeenCalled();

    await act(async () => {
      result.current.selectCategory("hospital");
    });
    expect(fetcher).toHaveBeenCalledWith({
      center,
      radius: 500,
      category: "hospital",
      force: undefined,
    });
  });

  it("re-queries when the radius changes and restores the cached radius", async () => {
    const fetcher = vi.fn(async () => [facility("a")]);
    const { result } = setup(fetcher);

    await act(async () => {
      result.current.selectCategory("restaurant");
    });
    await act(async () => {
      result.current.setRadius(500);
    });
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(fetcher).toHaveBeenLastCalledWith({
      center,
      radius: 500,
      category: "restaurant",
      force: undefined,
    });

    await act(async () => {
      result.current.setRadius(1000);
    });
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(result.current.radius).toBe(1000);
  });

  it("surfaces an error and retries the same query", async () => {
    const fetcher = vi
      .fn()
      .mockRejectedValueOnce(new Error("boom"))
      .mockResolvedValueOnce([facility("a")]);
    const { result } = setup(fetcher);

    await act(async () => {
      result.current.selectCategory("restaurant");
    });
    expect(result.current.error).not.toBe("");
    expect(result.current.facilities).toEqual([]);

    await act(async () => {
      result.current.retry();
    });
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(result.current.error).toBe("");
    expect(result.current.facilities).toHaveLength(1);
  });

  it("drops the cache and state when the listing changes", async () => {
    const fetcher = vi.fn(async () => [facility("a")]);
    const { result, rerender } = setup(fetcher);

    await act(async () => {
      result.current.selectCategory("restaurant");
    });
    expect(fetcher).toHaveBeenCalledTimes(1);

    rerender({ id: 2 });
    expect(result.current.category).toBeNull();
    expect(result.current.facilities).toEqual([]);

    await act(async () => {
      result.current.selectCategory("restaurant");
    });
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("ignores a stale response after switching categories", async () => {
    let resolveRestaurant: (items: Facility[]) => void = () => {};
    const fetcher = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise<Facility[]>((resolve) => {
            resolveRestaurant = resolve;
          })
      )
      .mockResolvedValueOnce([facility("gym")]);
    const { result } = setup(fetcher);

    act(() => {
      result.current.selectCategory("restaurant");
    });
    await act(async () => {
      result.current.selectCategory("gym");
    });
    await act(async () => {
      resolveRestaurant([facility("restaurant")]);
    });

    expect(result.current.category).toBe("gym");
    expect(result.current.facilities.map((item) => item.id)).toEqual(["gym"]);
  });
});

describe("useNearbyFacilities YouBike refresh", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-03T10:00:00+08:00"));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  async function selectYouBike(
    result: { current: ReturnType<typeof useNearbyFacilities> }
  ) {
    await act(async () => {
      result.current.selectCategory("youbike");
    });
  }

  it("refreshes every 5 minutes, not before", async () => {
    const fetcher = vi.fn(async () => [facility("youbike-1")]);
    const { result } = setupWithRefresh(fetcher, 201);
    await selectYouBike(result);
    expect(fetcher).toHaveBeenCalledTimes(1);

    await act(async () => {
      vi.advanceTimersByTime(299_999);
    });
    expect(fetcher).toHaveBeenCalledTimes(1);

    await act(async () => {
      vi.advanceTimersByTime(1);
      await Promise.resolve();
    });
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("allows a manual refresh once per minute per listing", async () => {
    const fetcher = vi.fn(async () => [facility("youbike-1")]);
    const { result } = setupWithRefresh(fetcher, 202);
    await selectYouBike(result);

    await act(async () => {
      result.current.manualRefresh();
      await Promise.resolve();
    });
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(result.current.canManualRefresh).toBe(false);

    await act(async () => {
      result.current.manualRefresh();
      await Promise.resolve();
    });
    expect(fetcher).toHaveBeenCalledTimes(2);

    await act(async () => {
      vi.advanceTimersByTime(60_000);
    });
    expect(result.current.canManualRefresh).toBe(true);

    await act(async () => {
      result.current.manualRefresh();
      await Promise.resolve();
    });
    expect(fetcher).toHaveBeenCalledTimes(3);
  });

  it("keeps the manual cooldown separate for each listing", async () => {
    const fetcher = vi.fn(async () => [facility("youbike-1")]);
    const { result, rerender } = setupWithRefresh(fetcher, 203);
    await selectYouBike(result);
    await act(async () => {
      result.current.manualRefresh();
      await Promise.resolve();
    });
    expect(fetcher).toHaveBeenCalledTimes(2);

    rerender({ id: 204 });
    await selectYouBike(result);
    await act(async () => {
      result.current.manualRefresh();
      await Promise.resolve();
    });
    expect(fetcher).toHaveBeenCalledTimes(4);
  });
});
