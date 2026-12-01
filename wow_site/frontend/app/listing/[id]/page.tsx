"use client";

import { useParams } from "next/navigation";
import { ListingDetail } from "@/components/ListingDetail";

export default function ListingPage() {
  const { id } = useParams<{ id: string }>();
  return <ListingDetail id={id} />;
}
