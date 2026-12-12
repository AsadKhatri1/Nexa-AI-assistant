"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import {
  clearAuthTokens,
  getAccessToken,
  getRefreshToken,
  setAuthTokens,
} from "@/lib/auth";
import { authApi } from "@/services/nexa-api";
import type { User } from "@/types";

export function useCurrentUser() {
  const hasToken = typeof window !== "undefined" && Boolean(getAccessToken());
  return useQuery<User>({
    queryKey: ["auth", "me"],
    queryFn: authApi.me,
    enabled: hasToken,
    retry: false,
    staleTime: 60_000,
  });
}

export function useLogin() {
  const router = useRouter();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: authApi.login,
    onSuccess: (data) => {
      setAuthTokens(data.access_token, data.refresh_token);
      queryClient.setQueryData(["auth", "me"], data.user);
      toast.success(`Welcome back, ${data.user.full_name.split(" ")[0]}`);
      router.push("/overview");
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not sign in");
    },
  });
}

export function useRegister() {
  const router = useRouter();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: authApi.register,
    onSuccess: (data) => {
      setAuthTokens(data.access_token, data.refresh_token);
      queryClient.setQueryData(["auth", "me"], data.user);
      toast.success("Account created. Welcome to Nexa!");
      router.push("/overview");
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not create account");
    },
  });
}

export function useLogout() {
  const router = useRouter();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async () => {
      const refreshToken = getRefreshToken();
      try {
        await authApi.logout(refreshToken);
      } catch {
        // Always clear local session even if server logout fails
      }
      clearAuthTokens();
    },
    onSettled: () => {
      queryClient.clear();
      router.push("/login");
    },
  });
}
