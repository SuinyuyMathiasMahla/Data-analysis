"use client";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useProject } from "@/lib/auth";
import { PageLoader } from "@/components/ui";

export default function ProjectIndex() {
  const { project } = useProject();
  const router = useRouter();
  useEffect(() => { router.replace(`/projects/${project.id}/${project.workflow.next_step}`); }, [project, router]);
  return <PageLoader />;
}
