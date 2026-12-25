"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageLoader } from "@/components/ui";

export default function Home() {
  const router = useRouter();
  useEffect(() => {
    api("/auth/me").then(() => router.replace("/projects")).catch(() => router.replace("/login"));
  }, [router]);
  return <PageLoader />;
}
