"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { assistantApi } from "@/services/nexa-api";

type SpeechRecognitionInstance = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

type SpeechRecognitionEventLike = {
  resultIndex: number;
  results: ArrayLike<{
    isFinal: boolean;
    0: { transcript: string };
  }>;
};

export interface UseVoiceInputResult {
  isListening: boolean;
  isTranscribing: boolean;
  isSupported: boolean;
  mode: "speech_recognition" | "audio_fallback" | "unsupported";
  interimTranscript: string;
  error: string | null;
  startListening: () => Promise<void>;
  stopListening: () => void;
  clearError: () => void;
}

export function useVoiceInput(onTranscript: (text: string) => void): UseVoiceInputResult {
  const [isListening, setIsListening] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [interimTranscript, setInterimTranscript] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<"speech_recognition" | "audio_fallback" | "unsupported">(
    "unsupported"
  );

  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    if (win.SpeechRecognition || win.webkitSpeechRecognition) {
      setMode("speech_recognition");
    } else if (
      typeof navigator !== "undefined" &&
      navigator.mediaDevices &&
      typeof MediaRecorder !== "undefined"
    ) {
      setMode("audio_fallback");
    } else {
      setMode("unsupported");
    }
  }, []);

  const stopTracks = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  };

  const stopListening = useCallback(() => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore
      }
      recognitionRef.current = null;
    }
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
    setIsListening(false);
  }, []);

  const startListening = useCallback(async () => {
    setError(null);
    setInterimTranscript("");

    if (mode === "unsupported") {
      setError(
        "Voice input is not supported in this browser. Please type your message or try Chrome, Edge, or Safari."
      );
      return;
    }

    if (mode === "speech_recognition") {
      const win = window as unknown as {
        SpeechRecognition?: new () => SpeechRecognitionInstance;
        webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
      };
      const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
      if (!SpeechRec) return;

      try {
        const recognition = new SpeechRec();
        recognition.lang = navigator.language || "en-US";
        recognition.continuous = true;
        recognition.interimResults = true;

        let finalParts: string[] = [];

        recognition.onresult = (event) => {
          let interim = "";
          for (let i = event.resultIndex; i < event.results.length; i++) {
            const res = event.results[i];
            if (res.isFinal) {
              finalParts.push(res[0].transcript.trim());
            } else {
              interim += res[0].transcript;
            }
          }
          const combined = [...finalParts, interim].filter(Boolean).join(" ").trim();
          setInterimTranscript(combined);
        };

        recognition.onerror = (ev) => {
          if (ev.error === "not-allowed" || ev.error === "service-not-allowed") {
            setError(
              "Microphone permission was denied. Enable microphone access in your browser settings to use voice input."
            );
          } else if (ev.error !== "aborted" && ev.error !== "no-speech") {
            setError(`Voice recognition error: ${ev.error}`);
          }
          setIsListening(false);
        };

        recognition.onend = () => {
          setIsListening(false);
          const committed = finalParts.join(" ").trim();
          if (committed) {
            onTranscript(committed);
          }
          setInterimTranscript("");
        };

        recognitionRef.current = recognition;
        recognition.start();
        setIsListening(true);
      } catch {
        setError("Could not start voice recognition. Check microphone permissions.");
        setIsListening(false);
      }
      return;
    }

    // Fallback: record audio via MediaRecorder and transcribe via backend API
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      recorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };

      recorder.onstop = async () => {
        stopTracks();
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        if (blob.size === 0) return;
        setIsTranscribing(true);
        try {
          const result = await assistantApi.transcribeAudio(blob);
          if (result.text) {
            onTranscript(result.text);
          } else {
            setError("No speech was detected in the recording.");
          }
        } catch (err) {
          setError(
            err instanceof Error
              ? err.message
              : "Audio transcription failed. You can type your message directly."
          );
        } finally {
          setIsTranscribing(false);
        }
      };

      recorder.start();
      setIsListening(true);
    } catch {
      stopTracks();
      setError(
        "Microphone permission was denied or no microphone was found. Please check your browser settings."
      );
      setIsListening(false);
    }
  }, [mode, onTranscript]);

  useEffect(() => {
    return () => {
      stopListening();
      stopTracks();
    };
  }, [stopListening]);

  return {
    isListening,
    isTranscribing,
    isSupported: mode !== "unsupported",
    mode,
    interimTranscript,
    error,
    startListening,
    stopListening,
    clearError: () => setError(null),
  };
}
