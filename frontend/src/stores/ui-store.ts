import { create } from "zustand";

interface UIState {
  mobileNavOpen: boolean;
  quickTaskOpen: boolean;
  quickNoteOpen: boolean;
  pendingAssistantPrompt: string | null;
  setMobileNavOpen: (open: boolean) => void;
  setQuickTaskOpen: (open: boolean) => void;
  setQuickNoteOpen: (open: boolean) => void;
  setPendingAssistantPrompt: (prompt: string | null) => void;
}

export const useUIStore = create<UIState>((set) => ({
  mobileNavOpen: false,
  quickTaskOpen: false,
  quickNoteOpen: false,
  pendingAssistantPrompt: null,
  setMobileNavOpen: (open) => set({ mobileNavOpen: open }),
  setQuickTaskOpen: (open) => set({ quickTaskOpen: open }),
  setQuickNoteOpen: (open) => set({ quickNoteOpen: open }),
  setPendingAssistantPrompt: (prompt) => set({ pendingAssistantPrompt: prompt }),
}));
