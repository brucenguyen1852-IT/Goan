import { createContext, useContext, type ReactNode } from "react";
import { createPortal } from "react-dom";

export interface Slots { note: HTMLElement | null; actions: HTMLElement | null }

const SlotsContext = createContext<Slots>({ note: null, actions: null });
export const SlotsProvider = SlotsContext.Provider;

export function Head({ note, children }: { note?: ReactNode; children?: ReactNode }) {
  const at = useContext(SlotsContext);
  return <>{note && at.note ? createPortal(note, at.note) : null}{children && at.actions ? createPortal(children, at.actions) : null}</>;
}
