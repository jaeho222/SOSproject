"use client";
import { useSyncExternalStore } from "react";

const KEY = "sos-name";
const read = () => {
  try {
    return localStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
};

/** 마지막에 쓴 이름. 로그인이 없어서 이 브라우저에만 기억한다. */
export const useSavedName = () => useSyncExternalStore(() => () => {}, read, () => "");

export function saveName(name: string) {
  try {
    localStorage.setItem(KEY, name.trim());
  } catch {}
}
