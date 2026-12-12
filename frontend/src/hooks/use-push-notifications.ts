"use client";

import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import { urlBase64ToUint8Array } from "@/lib/utils";
import { notificationsApi } from "@/services/nexa-api";

export type PushSupportState =
  | "checking"
  | "unsupported"
  | "denied"
  | "prompt"
  | "granted";

export function usePushNotifications() {
  const [permission, setPermission] = useState<PushSupportState>("checking");
  const [isSubscribed, setIsSubscribed] = useState(false);
  const [isLoading, setIsLoading] = useState(false);

  const refreshState = useCallback(async () => {
    if (
      typeof window === "undefined" ||
      !("serviceWorker" in navigator) ||
      !("PushManager" in window) ||
      !("Notification" in window)
    ) {
      setPermission("unsupported");
      setIsSubscribed(false);
      return;
    }

    const perm = Notification.permission;
    setPermission(perm === "default" ? "prompt" : perm);

    try {
      const reg = await navigator.serviceWorker.getRegistration("/sw.js");
      if (reg) {
        const sub = await reg.pushManager.getSubscription();
        setIsSubscribed(Boolean(sub));
      } else {
        setIsSubscribed(false);
      }
    } catch {
      setIsSubscribed(false);
    }
  }, []);

  useEffect(() => {
    void refreshState();
  }, [refreshState]);

  const subscribe = useCallback(async () => {
    if (permission === "unsupported") {
      toast.error("Browser push notifications are not supported in this browser.");
      return false;
    }

    setIsLoading(true);
    try {
      const vapid = await notificationsApi.getVapidKey();
      if (!vapid.configured || !vapid.public_key) {
        toast.error(
          "Web Push is not configured on the server (missing VAPID keys). In-app and email notifications remain available."
        );
        return false;
      }

      const perm = await Notification.requestPermission();
      setPermission(perm === "default" ? "prompt" : perm);
      if (perm !== "granted") {
        toast.error(
          "Browser notification permission was not granted. You can still use in-app or email reminders."
        );
        return false;
      }

      const reg = await navigator.serviceWorker.register("/sw.js");
      await navigator.serviceWorker.ready;

      let sub = await reg.pushManager.getSubscription();
      if (!sub) {
        sub = await reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: urlBase64ToUint8Array(vapid.public_key),
        });
      }

      const json = sub.toJSON();
      if (!json.endpoint || !json.keys?.p256dh || !json.keys?.auth) {
        throw new Error("Invalid browser push subscription payload.");
      }

      await notificationsApi.createPushSubscription({
        endpoint: json.endpoint,
        keys: {
          p256dh: json.keys.p256dh,
          auth: json.keys.auth,
        },
        user_agent: navigator.userAgent,
      });

      setIsSubscribed(true);
      toast.success("Browser push notifications enabled.");
      return true;
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to enable push notifications");
      return false;
    } finally {
      setIsLoading(false);
    }
  }, [permission]);

  const unsubscribe = useCallback(async () => {
    setIsLoading(true);
    try {
      const reg = await navigator.serviceWorker.getRegistration("/sw.js");
      const sub = await reg?.pushManager.getSubscription();
      if (sub) {
        const endpoint = sub.endpoint;
        await sub.unsubscribe();
        const serverSubs = await notificationsApi.listPushSubscriptions();
        const match = serverSubs.find((s) => s.endpoint === endpoint);
        if (match) {
          await notificationsApi.deletePushSubscription(match.id);
        }
      }
      setIsSubscribed(false);
      toast.success("Browser push notifications disabled on this device.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not disable push notifications");
    } finally {
      setIsLoading(false);
    }
  }, []);

  return {
    permission,
    isSubscribed,
    isLoading,
    subscribe,
    unsubscribe,
    refreshState,
  };
}
