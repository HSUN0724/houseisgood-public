import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { fetchHouseList, fetchMeta } from "../api/client";
import type { HouseQuery, SortBy } from "../api/types";
import { useFetch } from "../hooks/useFetch";
import StateView from "../components/StateView";
import FilterBar from "../components/FilterBar";
import HouseCard from "../components/HouseCard";
import Pagination from "../components/Pagination";
import styles from "./HouseListPage.module.css";

const PAGE_SIZE = 20;

const SORTS: SortBy[] = ["newest", "rent_asc", "rent_desc"];

function parseSort(value: string | null): SortBy {
  return SORTS.includes(value as SortBy) ? (value as SortBy) : "newest";
}

function parsePositiveInt(value: string | null): number | undefined {
  if (value == null || value === "") return undefined;
  const n = Number(value);
  return Number.isFinite(n) && n >= 0 ? n : undefined;
}

export default function HouseListPage() {
  const [params, setParams] = useSearchParams();

  const district = params.get("district") ?? "";
  const rentMin = params.get("rentMin") ?? "";
  const rentMax = params.get("rentMax") ?? "";
  const mrt = params.get("mrt") ?? "";
  const sort = parseSort(params.get("sort"));
  const page = Math.max(1, Number(params.get("page")) || 1);

  // 把 UI 狀態（URL query）映射成後端認得的 API 參數。
  const query: HouseQuery = useMemo(
    () => ({
      limit: PAGE_SIZE,
      offset: (page - 1) * PAGE_SIZE,
      district: district || undefined,
      rent_min: parsePositiveInt(rentMin),
      rent_max: parsePositiveInt(rentMax),
      mrt: mrt || undefined,
      sort,
    }),
    [district, rentMin, rentMax, mrt, sort, page],
  );

  // 以完整查詢字串作為唯一相依，確保任何篩選/分頁變動都會重新抓取。
  const queryKey = params.toString();

  const listState = useFetch(
    (signal) => fetchHouseList(query, signal),
    [queryKey],
  );

  const metaState = useFetch((signal) => fetchMeta(signal), []);

  const pageCount = useMemo(() => {
    const total = listState.data?.total ?? 0;
    return Math.max(1, Math.ceil(total / PAGE_SIZE));
  }, [listState.data]);

  const updateParam = (name: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value === "") {
      next.delete(name);
    } else {
      next.set(name, value);
    }
    if (name !== "page") {
      next.delete("page"); // 改變篩選時回到第一頁
    }
    setParams(next, { replace: false });
  };

  const setPage = (p: number) => {
    const next = new URLSearchParams(params);
    next.set("page", String(p));
    setParams(next);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <div>
      <StateView loading={metaState.loading} error={null}>
        <FilterBar
          district={district}
          rentMin={rentMin}
          rentMax={rentMax}
          mrt={mrt}
          sort={sort}
          districts={metaState.data?.districts ?? []}
          mrtBuckets={metaState.data?.mrt_buckets ?? []}
          onChange={updateParam}
        />
      </StateView>

      <StateView loading={listState.loading} error={listState.error}>
        {listState.data && listState.data.items.length > 0 ? (
          <>
            <div className={styles.grid}>
              {listState.data.items.map((house) => (
                <HouseCard key={house.house_id} house={house} />
              ))}
            </div>
            <Pagination
              page={page}
              pageCount={pageCount}
              total={listState.data.total}
              onChange={setPage}
            />
          </>
        ) : (
          <div className={styles.empty}>沒有符合條件的房源</div>
        )}
      </StateView>
    </div>
  );
}
