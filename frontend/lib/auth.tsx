"use client";
import { createContext, useContext } from "react";

export type User = { id: number; email: string; name: string };
export const AuthContext = createContext<{ user: User; setUser: (u: User) => void; logout: () => Promise<void> } | null>(null);
export function useAuth() {
  const c = useContext(AuthContext);
  if (!c) throw new Error("useAuth outside provider");
  return c;
}

export type Step = { number: number; key: string; label: string; complete: boolean; stale: boolean; locked: boolean; count?: number; dirty?: boolean };
export type Project = {
  id: number; name: string; description: string; research_question: string; hypothesis: string;
  created_at: string; updated_at: string; status: string; last_step: string; finalized: boolean;
  workflow: { steps: Step[]; status: string; last_step: string; next_step: string; data_version: number; cleaning_finalized: boolean };
};
export const ProjectContext = createContext<{ project: Project; refresh: () => Promise<void> } | null>(null);
export function useProject() {
  const c = useContext(ProjectContext);
  if (!c) throw new Error("useProject outside provider");
  return c;
}
