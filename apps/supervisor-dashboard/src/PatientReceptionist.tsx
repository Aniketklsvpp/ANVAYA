import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import type { components } from "./api/generated/schema";
import {
  IconAlertTriangle,
  IconCalendar,
  IconCheckCircle,
  IconClock,
  IconMic,
  IconMicOff,
  IconPhone,
  IconSend,
  IconShieldCheck,
  IconUser,
  IconVolume2,
  IconVolumeX,
} from "./components/ui/Icons";
import {
  AlertBanner,
  AppHeader,
  ConfirmDialog,
  EmptyState,
  StatusBadge,
} from "./components/ui/UiPrimitives";
import { formatLanguageLabel } from "./utils/formatters";

type LanguageCode = "en" | "hi" | "kn" | "hinglish" | "kanglish";
type BaseLanguage = "en" | "hi" | "kn";

type VoiceState =
  | "pre_session"
  | "ready"
  | "requesting_mic"
  | "listening"
  | "transcribing"
  | "processing"
  | "speaking"
  | "mic_error"
  | "expired";

type Session = {
  session_id: string;
  session_token: string;
  call_id: string;
  journey_id: string;
  expires_at: string;
  greeting: string;
  language?: string;
};

type Message = {
  role: "patient" | "receptionist" | "system";
  text: string;
};

type ProviderStatus = {
  ollama: "available" | "unavailable";
  llm_model: string;
  speech_to_text: "available" | "unavailable";
  speech_to_text_model: string;
  text_to_speech: "available" | "unavailable";
  text_to_speech_provider: string;
  active_language?: string;
  tts_languages?: Record<string, "available" | "unavailable">;
  fallback: string;
};

type Department = components["schemas"]["DepartmentSummary"];
type Doctor = components["schemas"]["DoctorSummary"];
type Slot = components["schemas"]["SlotSummary"];

type Booking = {
  booking_reference: string;
  doctor_name: string;
  department_name: string;
  start_time: string;
  preparation_instructions: string[];
  notifications: Array<{ template_code: string; status: string; message: string }>;
};

const API_BASE =
  import.meta.env.VITE_ANVAYA_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1";
const HOSPITAL_ID =
  import.meta.env.VITE_ANVAYA_HOSPITAL_ID ?? "11111111-1111-1111-1111-111111111111";
const BRANCH_ID =
  import.meta.env.VITE_ANVAYA_BRANCH_ID ?? "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";

class ReceptionApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function baseLanguageOf(code: LanguageCode): BaseLanguage {
  if (code === "hinglish") return "hi";
  if (code === "kanglish") return "kn";
  return code;
}

function normalizeLanguageCode(raw: string | undefined | null): LanguageCode {
  const cleaned = (raw ?? "en").trim().toLowerCase();
  if (
    cleaned === "en" ||
    cleaned === "hi" ||
    cleaned === "kn" ||
    cleaned === "hinglish" ||
    cleaned === "kanglish"
  ) {
    return cleaned;
  }
  return "en";
}

function errorText(body: unknown, fallback: string): string {
  if (typeof body === "object" && body !== null && "error" in body) {
    const error = body.error;
    if (typeof error === "object" && error !== null && "message" in error) {
      const message = error.message;
      if (typeof message === "string") return message;
    }
  }
  return fallback;
}

function localDateOffset(offset: number): string {
  const date = new Date();
  date.setDate(date.getDate() + offset);
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function PatientReceptionist() {
  const [session, setSession] = useState<Session | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [isOnline, setIsOnline] = useState(
    typeof navigator !== "undefined" ? navigator.onLine : true,
  );
  const [language, setLanguage] = useState<LanguageCode>("en");
  const [providers, setProviders] = useState<ProviderStatus | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [verifiedName, setVerifiedName] = useState<string | null>(null);
  const [lookupKey, setLookupKey] = useState<"phone_number" | "mrn" | "email">("phone_number");
  const [lookupValue, setLookupValue] = useState("");
  const [verificationId, setVerificationId] = useState<string | null>(null);
  const [demoCode, setDemoCode] = useState<string | null>(null);
  const [otpCode, setOtpCode] = useState("");
  const [registration, setRegistration] = useState({
    full_name: "",
    date_of_birth: "",
    gender: "UNDISCLOSED",
    phone_number: "",
    email: "",
    consent_recorded: false,
    explicit_confirmation: false,
  });

  const [departments, setDepartments] = useState<Department[]>([]);
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [departmentId, setDepartmentId] = useState("");
  const [doctorId, setDoctorId] = useState("");
  const [appointmentDate, setAppointmentDate] = useState(localDateOffset(1));
  const [slots, setSlots] = useState<Slot[]>([]);
  const [availabilitySearched, setAvailabilitySearched] = useState(false);
  const [selectedSlot, setSelectedSlot] = useState("");
  const [bookingConfirmed, setBookingConfirmed] = useState(false);
  const [booking, setBooking] = useState<Booking | null>(null);
  const [appointments, setAppointments] = useState<
    Array<{
      booking_reference: string;
      doctor_name: string;
      department_name: string;
      start_time: string;
    }>
  >([]);

  const [escalated, setEscalated] = useState(false);
  const [endDialogOpen, setEndDialogOpen] = useState(false);

  const [recording, setRecording] = useState(false);
  const [requestingMic, setRequestingMic] = useState(false);
  const [speakingAudio, setSpeakingAudio] = useState(false);
  const [micErrorState, setMicErrorState] = useState(false);

  const mediaRecorder = useRef<MediaRecorder | null>(null);
  const mediaStream = useRef<MediaStream | null>(null);
  const audioUrl = useRef<string | null>(null);
  const audioElement = useRef<HTMLAudioElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    document.title = "ANVAYA — Patient Receptionist";
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
      mediaRecorder.current?.stop();
      mediaStream.current?.getTracks().forEach((track) => track.stop());
      audioElement.current?.pause();
      if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
    };
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "auto", block: "end" });
  }, [messages]);

  function stopPlayback() {
    if (audioElement.current) {
      audioElement.current.pause();
      audioElement.current = null;
    }
    setSpeakingAudio(false);
  }

  function resetConversationState() {
    stopPlayback();
    mediaRecorder.current?.stop();
    mediaStream.current?.getTracks().forEach((track) => track.stop());
    setRecording(false);
    setSession(null);
    setVerifiedName(null);
    setVerificationId(null);
    setDemoCode(null);
    setOtpCode("");
    setSlots([]);
    setSelectedSlot("");
    setBookingConfirmed(false);
    setBooking(null);
    setAppointments([]);
    setEscalated(false);
    setAvailabilitySearched(false);
  }

  async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    if (session?.session_token) headers.set("Authorization", `Bearer ${session.session_token}`);
    if (init.body && !(init.body instanceof FormData)) {
      headers.set("Content-Type", "application/json");
    }
    let response: Response;
    try {
      response = await fetch(`${API_BASE}${path}`, { ...init, headers });
    } catch {
      throw new Error(
        "The receptionist service could not be reached. Check your connection and retry.",
      );
    }
    const body: unknown = response.headers.get("content-type")?.includes("application/json")
      ? await response.json()
      : null;
    if (!response.ok) {
      if (response.status === 401 && session) {
        setSessionExpired(true);
        setSession(null);
      }
      throw new ReceptionApiError(
        response.status,
        errorText(body, `Request failed (${response.status}).`),
      );
    }
    return body as T;
  }

  async function startConversation() {
    setBusy("Starting conversation");
    setError(null);
    setNotice(null);
    setSessionExpired(false);
    setMicErrorState(false);
    try {
      const started = await api<Session>("/receptionist/sessions", {
        method: "POST",
        body: JSON.stringify({
          hospital_id: HOSPITAL_ID,
          branch_id: BRANCH_ID,
          language,
        }),
      });
      const resolvedLanguage = started.language
        ? normalizeLanguageCode(started.language)
        : language;
      setSession(started);
      setLanguage(resolvedLanguage);
      setMessages([{ role: "receptionist", text: started.greeting }]);
      setEscalated(false);
      setVerifiedName(null);
      setBooking(null);
      setSlots([]);
      setSelectedSlot("");
      setBookingConfirmed(false);
      setAvailabilitySearched(false);

      const baseLang = baseLanguageOf(resolvedLanguage);
      const [statusResult, departmentResult, doctorResult] = await Promise.all([
        fetch(`${API_BASE}/receptionist/providers?language=${encodeURIComponent(baseLang)}`, {
          headers: { Authorization: `Bearer ${started.session_token}` },
        }).then(async (response) => {
          if (!response.ok) throw new Error("Could not check local provider status.");
          return (await response.json()) as ProviderStatus;
        }),
        fetch(`${API_BASE}/receptionist/departments`, {
          headers: { Authorization: `Bearer ${started.session_token}` },
        }).then(async (response) => {
          if (!response.ok) throw new Error("Could not load hospital departments.");
          return (await response.json()) as { departments: Department[] };
        }),
        fetch(`${API_BASE}/receptionist/doctors`, {
          headers: { Authorization: `Bearer ${started.session_token}` },
        })
          .then(async (response) => {
            if (!response.ok) return { doctors: [] as Doctor[] };
            return (await response.json()) as { doctors: Doctor[] };
          })
          .catch(() => ({ doctors: [] as Doctor[] })),
      ]);
      setProviders(statusResult);
      setDepartments(departmentResult.departments);
      setDoctors(doctorResult.doctors);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start the conversation.");
    } finally {
      setBusy(null);
    }
  }

  async function endConversation() {
    if (!session) return;
    setBusy("Ending conversation");
    setError(null);
    try {
      await api<{ status: string }>("/receptionist/sessions/end", { method: "POST" });
      resetConversationState();
      setNotice("Conversation ended cleanly. You can start a new conversation whenever ready.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not close session cleanly.");
    } finally {
      setEndDialogOpen(false);
      setBusy(null);
    }
  }

  async function sendTurn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || !session || busy || escalated) return;
    setDraft("");
    setMessages((current) => [...current, { role: "patient", text }]);
    setBusy("Waiting for receptionist response");
    setError(null);
    try {
      const result = await api<{
        assistant_reply: string;
        escalated: boolean;
        department: string | null;
        preferred_date: string | null;
        availability_slots: Slot[];
        session_language?: string;
      }>("/receptionist/turns", {
        method: "POST",
        body: JSON.stringify({ text, language: baseLanguageOf(language) }),
      });
      if (result.session_language) {
        const nextBase = baseLanguageOf(normalizeLanguageCode(result.session_language));
        if (nextBase !== baseLanguageOf(language)) {
          setLanguage(normalizeLanguageCode(result.session_language));
        }
      }
      setMessages((current) => [
        ...current,
        { role: "receptionist", text: result.assistant_reply },
      ]);
      setSlots(result.availability_slots);
      setSelectedSlot("");
      if (result.availability_slots.length > 0) setAvailabilitySearched(true);
      if (result.preferred_date) setAppointmentDate(result.preferred_date);
      if (result.department) {
        const department = departments.find(
          (item) => item.name.toLocaleLowerCase() === result.department?.toLocaleLowerCase(),
        );
        if (department) setDepartmentId(department.department_id);
      }
      if (result.escalated) {
        setEscalated(true);
        setMessages((current) => [
          ...current,
          {
            role: "system",
            text: "Emergency escalation alert recorded for hospital triage staff. Routine scheduling is paused.",
          },
        ]);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not send this message.");
    } finally {
      setBusy(null);
    }
  }

  async function lookupPatient(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session || !lookupValue.trim()) return;
    setBusy("Checking patient record");
    setError(null);
    try {
      const result = await api<{
        match_found: boolean;
        masked_contact_hint: string | null;
      }>("/receptionist/patients/lookup", {
        method: "POST",
        body: JSON.stringify({ [lookupKey]: lookupValue.trim() }),
      });
      if (!result.match_found) {
        setError(
          "No matching patient record was found. You can register as a new patient below or ask staff for help.",
        );
        return;
      }
      const started = await api<{ verification_id: string; message: string }>(
        "/receptionist/patients/verification/start",
        { method: "POST", body: JSON.stringify({ method: "SMS_OTP" }) },
      );
      setVerificationId(started.verification_id);
      const inbox = await api<{ code: string; warning: string }>(
        `/receptionist/patients/verification/${started.verification_id}/demo-code`,
      );
      setDemoCode(inbox.code);
      setNotice(`${started.message} ${inbox.warning}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Patient lookup could not be completed.");
    } finally {
      setBusy(null);
    }
  }

  async function verifyPatient(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session || !verificationId || !otpCode.trim()) return;
    setBusy("Verifying identity");
    setError(null);
    try {
      const result = await api<{ display_name: string }>(
        "/receptionist/patients/verification/verify",
        { method: "POST", body: JSON.stringify({ otp_code: otpCode.trim() }) },
      );
      setVerifiedName(result.display_name);
      setVerificationId(null);
      setDemoCode(null);
      setOtpCode("");
      setNotice("Your identity has been verified for this session.");
      setError(null);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Verification failed. No patient details were disclosed.",
      );
    } finally {
      setBusy(null);
    }
  }

  async function registerPatient(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session) return;
    setBusy("Registering patient");
    setError(null);
    try {
      const result = await api<{ display_name: string }>("/receptionist/patients/register", {
        method: "POST",
        body: JSON.stringify({
          ...registration,
          email: registration.email || null,
          preferred_language: baseLanguageOf(language),
        }),
      });
      setVerifiedName(result.display_name);
      setNotice("Registration complete and identity verified for this session.");
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Registration could not be completed.");
    } finally {
      setBusy(null);
    }
  }

  async function loadAvailability(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session) return;
    setBusy("Checking slot availability");
    setError(null);
    setSelectedSlot("");
    setAvailabilitySearched(true);
    try {
      const params = new URLSearchParams({
        date_from: appointmentDate,
        date_to: appointmentDate,
      });
      if (departmentId) params.set("department_id", departmentId);
      if (doctorId) params.set("doctor_id", doctorId);
      const result = await api<{ slots: Slot[] }>(
        `/receptionist/availability?${params.toString()}`,
      );
      setSlots(result.slots);
      if (result.slots.length === 0) {
        setError("No open appointments were found for that date. Try another date, doctor, or department.");
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Availability could not be loaded.");
    } finally {
      setBusy(null);
    }
  }

  async function bookAppointment() {
    if (!session || !selectedSlot || !bookingConfirmed || !verifiedName || busy) return;
    const slot = slots.find((item) => item.slot_id === selectedSlot);
    if (!slot) return;
    setBusy("Booking appointment");
    setError(null);
    setBooking(null);
    try {
      const result = await api<Booking>("/receptionist/appointments", {
        method: "POST",
        body: JSON.stringify({
          slot_id: slot.slot_id,
          consultation_type: slot.consultation_type,
          explicit_confirmation: true,
        }),
      });
      setBooking(result);
      setBookingConfirmed(false);
      setSlots((current) => current.filter((item) => item.slot_id !== slot.slot_id));
      setSelectedSlot("");
      setMessages((current) => [
        ...current,
        {
          role: "system",
          text: `Booking confirmed (${result.booking_reference}): ${result.doctor_name}, ${result.department_name}.`,
        },
      ]);
    } catch (reason) {
      const msg = reason instanceof Error ? reason.message : "The appointment was not booked.";
      if (/no longer available|booked concurrently|unavailable/i.test(msg)) {
        setSlots((current) => current.filter((item) => item.slot_id !== slot.slot_id));
        setSelectedSlot("");
        setBookingConfirmed(false);
      }
      setError(msg);
    } finally {
      setBusy(null);
    }
  }

  async function loadAppointments() {
    if (!session || !verifiedName) return;
    setBusy("Loading your appointments");
    setError(null);
    try {
      const result = await api<{ appointments: typeof appointments }>(
        "/receptionist/patients/appointments",
      );
      setAppointments(result.appointments);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Appointments could not be loaded.");
    } finally {
      setBusy(null);
    }
  }

  async function requestHumanHelp() {
    if (!session || busy) return;
    setBusy("Contacting hospital staff");
    setError(null);
    try {
      const result = await api<{ message: string }>("/receptionist/assistance", {
        method: "POST",
      });
      setEscalated(true);
      setMessages((current) => [...current, { role: "receptionist", text: result.message }]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not notify hospital staff.");
    } finally {
      setBusy(null);
    }
  }

  async function changeLanguage(nextLanguage: LanguageCode) {
    const previousLanguage = language;
    setLanguage(nextLanguage);
    if (!session) return;
    setError(null);
    try {
      const updated = await api<{
        session_language: LanguageCode;
        call_language?: LanguageCode;
        text_to_speech: "available" | "unavailable";
        tts_available: boolean;
        message: string;
      }>("/receptionist/sessions/language", {
        method: "PATCH",
        body: JSON.stringify({ language: nextLanguage }),
      });
      const persisted = normalizeLanguageCode(updated.call_language ?? updated.session_language);
      setLanguage(persisted);
      setProviders((current) =>
        current
          ? {
              ...current,
              active_language: updated.session_language,
              text_to_speech: updated.text_to_speech,
            }
          : current,
      );
      if (!updated.tts_available) {
        setNotice(updated.message);
      } else {
        setNotice(`Conversation language updated to ${formatLanguageLabel(persisted)}.`);
      }
    } catch (reason) {
      setLanguage(previousLanguage);
      setError(reason instanceof Error ? reason.message : "Could not update session language.");
    }
  }

  async function speak(text: string) {
    if (!session) return;
    stopPlayback();
    setError(null);
    setSpeakingAudio(true);
    try {
      const response = await fetch(`${API_BASE}/receptionist/speech/synthesize`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${session.session_token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ text, language: baseLanguageOf(language) }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(errorText(body, "Local speech output is unavailable."));
      }
      const blob = await response.blob();
      if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
      audioUrl.current = URL.createObjectURL(blob);
      const audio = new Audio(audioUrl.current);
      audioElement.current = audio;
      audio.onended = () => setSpeakingAudio(false);
      audio.onerror = () => setSpeakingAudio(false);
      await audio.play();
    } catch (reason) {
      setSpeakingAudio(false);
      setError(
        reason instanceof Error
          ? reason.message
          : "Local speech output is unavailable. The written response remains available.",
      );
    }
  }

  async function transcribe(blob: Blob) {
    if (!session) return;
    const formData = new FormData();
    formData.append("audio", blob, "patient-recording.webm");
    setBusy("Transcribing audio locally");
    setError(null);
    try {
      const response = await fetch(
        `${API_BASE}/receptionist/speech/transcribe?language=${encodeURIComponent(
          baseLanguageOf(language),
        )}`,
        {
          method: "POST",
          headers: { Authorization: `Bearer ${session.session_token}` },
          body: formData,
        },
      );
      const result = await response.json();
      if (!response.ok) {
        throw new Error(
          errorText(result, "Local transcription is unavailable. You can type instead."),
        );
      }
      setDraft(result.text);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Local transcription is unavailable. You can type instead.",
      );
    } finally {
      setBusy(null);
    }
  }

  async function toggleRecording() {
    if (recording) {
      mediaRecorder.current?.stop();
      mediaStream.current?.getTracks().forEach((track) => track.stop());
      setRecording(false);
      return;
    }
    setError(null);
    setMicErrorState(false);
    setRequestingMic(true);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStream.current = stream;
      const recorder = new MediaRecorder(stream);
      const chunks: BlobPart[] = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size) chunks.push(event.data);
      };
      recorder.onstop = () => {
        mediaStream.current?.getTracks().forEach((track) => track.stop());
        const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
        if (blob.size) void transcribe(blob);
      };
      mediaRecorder.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      setMicErrorState(true);
      setError(
        "Microphone access is unavailable. Check browser permission in the address bar or type your message instead.",
      );
    } finally {
      setRequestingMic(false);
    }
  }

  const unavailable = !session || !!busy || escalated;
  const activeBaseLang = baseLanguageOf(language);
  const activeTtsStatus =
    providers?.tts_languages?.[activeBaseLang] ??
    providers?.tts_languages?.[language] ??
    providers?.text_to_speech ??
    "unavailable";

  const voiceState: VoiceState = sessionExpired
    ? "expired"
    : !session
      ? "pre_session"
      : requestingMic
        ? "requesting_mic"
        : recording
          ? "listening"
          : busy?.startsWith("Transcribing")
            ? "transcribing"
            : busy
              ? "processing"
              : speakingAudio
                ? "speaking"
                : micErrorState
                  ? "mic_error"
                  : "ready";

  const voiceLabelMap: Record<VoiceState, string> = {
    pre_session: "Start a conversation to enable voice and chat",
    ready: "Ready — click Use microphone or type below",
    requesting_mic: "Requesting microphone permission…",
    listening: "Listening — microphone capture active",
    transcribing: "Processing recorded speech locally…",
    processing: busy ?? "Waiting for response…",
    speaking: "Speaking response locally",
    mic_error: "Microphone inactive — typed messaging ready",
    expired: "Session expired or disconnected",
  };

  const filteredDoctors = useMemo(
    () =>
      departmentId
        ? doctors.filter((doc) => doc.department_id === departmentId)
        : doctors,
    [doctors, departmentId],
  );

  // Booking workflow stage tracker
  const step1Done = messages.length > 1 || availabilitySearched || slots.length > 0;
  const step2Done = Boolean(verifiedName);
  const step3Done = Boolean(selectedSlot) || Boolean(booking);
  const step4Done = Boolean(bookingConfirmed && selectedSlot) || Boolean(booking);
  const step5Done = Boolean(booking);

  return (
    <div className="patient-app">
      <AppHeader
        subtitle="Virtual Hospital Receptionist"
        navLinkHref="/"
        navLinkLabel="Supervisor Console"
        rightSlot={
          session ? (
            <StatusBadge tone="ok" icon={<IconShieldCheck size={12} />} preserveCase>
              Active · {formatLanguageLabel(language)}
            </StatusBadge>
          ) : (
            <StatusBadge tone="neutral" preserveCase>
              No Login Required
            </StatusBadge>
          )
        }
      />

      <main className="patient-main">
        {!isOnline && (
          <AlertBanner tone="danger" role="alert" title="Network Offline">
            Your browser appears offline. Keep this page open and retry once connected.
          </AlertBanner>
        )}

        {sessionExpired && (
          <AlertBanner
            tone="warn"
            role="alert"
            title="Reception Session Expired"
            actions={
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void startConversation()}
              >
                Start new conversation
              </button>
            }
          >
            Your temporary session timed out for security. Start a new conversation to continue.
          </AlertBanner>
        )}

        <section className="patient-intro panel">
          <div>
            <p className="patient-eyebrow">
              VOICE-FIRST HOSPITAL RECEPTION{" "}
              <span className="patient-eyebrow-dot" aria-hidden="true">
                ·
              </span>{" "}
              ZERO ACCOUNT REQUIRED
            </p>
            <h1>
              <span className="editorial-italic">Welcome to</span>{" "}
              ANVA<span className="brand-wordmark-coral">YA</span> Hospital Reception
            </h1>
            <p>
              Speak or type in English, Hindi, Kannada, Hinglish, or Kanglish. Verify your identity
              by OTP or new-patient registration before booking, or request hospital staff anytime.
              ANVAYA never diagnoses or prescribes treatment.
            </p>
          </div>
          <div className="patient-intro-controls">
            <label className="patient-lang-label">
              <span>Language</span>
              <select
                aria-label="Conversation language"
                value={language}
                onChange={(event) => void changeLanguage(event.target.value as LanguageCode)}
                disabled={!!busy}
              >
                <option value="en">English</option>
                <option value="hi">हिन्दी (Hindi)</option>
                <option value="kn">ಕನ್ನಡ (Kannada)</option>
                <option value="hinglish">Hinglish</option>
                <option value="kanglish">Kanglish</option>
              </select>
            </label>
            {!session ? (
              <button
                className="btn btn-coral patient-start-btn"
                type="button"
                onClick={() => void startConversation()}
                disabled={!!busy}
              >
                <IconPhone size={14} />
                {busy ?? "Start conversation"}
              </button>
            ) : (
              <>
                <div className="patient-session-badge" role="status">
                  Session active ({language}) · expires{" "}
                  {new Date(session.expires_at).toLocaleTimeString()}
                </div>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setEndDialogOpen(true)}
                  disabled={!!busy}
                >
                  End conversation
                </button>
              </>
            )}
          </div>
        </section>

        {providers && (
          <section className="patient-provider-row" aria-label="Local provider status">
            <StatusBadge
              tone={providers.ollama === "available" ? "ok" : "warn"}
              preserveCase
            >
              LLM · {providers.ollama === "available" ? providers.llm_model : "rules fallback"}
            </StatusBadge>
            <StatusBadge
              tone={providers.speech_to_text === "available" ? "ok" : "warn"}
              preserveCase
            >
              Speech recognition ({language}) · {providers.speech_to_text}
            </StatusBadge>
            <StatusBadge
              tone={activeTtsStatus === "available" ? "ok" : "warn"}
              icon={
                activeTtsStatus === "available" ? (
                  <IconVolume2 size={12} />
                ) : (
                  <IconVolumeX size={12} />
                )
              }
              preserveCase
            >
              Local speech ({language}) · {activeTtsStatus}
            </StatusBadge>
            <span className="patient-provider-note">{providers.fallback}</span>
          </section>
        )}

        {escalated && (
          <AlertBanner
            tone="danger"
            role="region"
            ariaLabel="Emergency Escalation Status"
            title="Human Assistance & Triage Escalation Requested"
          >
            A staff assistance request has been recorded. This does not connect your call to staff.
            Routine automated actions are paused. If you have severe medical symptoms, call emergency
            services (108) or go to the nearest emergency department now.
          </AlertBanner>
        )}

        {notice && (
          <div className="patient-notice" role="status">
            {notice}
          </div>
        )}
        {error && (
          <div className="patient-error" role="alert">
            {error}
          </div>
        )}

        <div className="patient-columns">
          <section className="panel patient-chat" aria-label="Receptionist Conversation">
            <div className="panel-header patient-chat-header">
              <div>
                <div className="patient-chat-title-row">
                  <h2 className="panel-title">Conversation</h2>
                  <span
                    className={`patient-chat-status-dot ${
                      voiceState === "listening"
                        ? "recording"
                        : voiceState === "speaking"
                          ? "speaking"
                          : session && !escalated
                            ? "active"
                            : ""
                    }`}
                    aria-hidden="true"
                  />
                </div>
                <p className="panel-subtitle">
                  Use microphone or text below. Audio stays local to this device.
                </p>
              </div>
              <div className="patient-chat-header-pills">
                <div className="patient-voice-pill" aria-label="Voice status">
                  <span
                    className={`voice-dot ${
                      voiceState === "listening"
                        ? "recording"
                        : voiceState === "speaking"
                          ? "speaking"
                          : voiceState === "ready"
                            ? "ready"
                            : ""
                    }`}
                  />
                  <span>{voiceLabelMap[voiceState]}</span>
                </div>
                {speakingAudio && (
                  <button type="button" className="btn patient-stop-audio-btn" onClick={stopPlayback}>
                    <IconVolumeX size={13} />
                    Stop audio
                  </button>
                )}
                {verifiedName && (
                  <StatusBadge tone="ok" icon={<IconShieldCheck size={12} />} preserveCase>
                    Verified · {verifiedName}
                  </StatusBadge>
                )}
              </div>
            </div>

            <div className="patient-messages" aria-live="polite">
              {messages.length === 0 ? (
                <EmptyState
                  icon={<IconMic size={20} />}
                  title="Ready when you are"
                  description="Click Start conversation above to speak or type with ANVAYA."
                />
              ) : (
                messages.map((message, index) => (
                  <article
                    className={`patient-message ${
                      message.role === "system" ? "system-alert" : message.role
                    }`}
                    key={`${index}-${message.role}`}
                  >
                    <strong>
                      {message.role === "patient"
                        ? "You"
                        : message.role === "system"
                          ? "System Notice"
                          : "ANVAYA"}
                    </strong>
                    <p>{message.text}</p>
                    {message.role === "receptionist" && session && (
                      <button
                        className="patient-link-button"
                        type="button"
                        disabled={activeTtsStatus !== "available" || speakingAudio}
                        title={
                          activeTtsStatus !== "available"
                            ? `Local voice playback is unavailable for ${language}`
                            : "Read this reply aloud using local voice"
                        }
                        onClick={() => void speak(message.text)}
                      >
                        <IconVolume2 size={12} />
                        {activeTtsStatus === "available"
                          ? "Read aloud"
                          : "Written response only (TTS unavailable)"}
                      </button>
                    )}
                  </article>
                ))
              )}
              <div ref={messagesEndRef} />
            </div>

            <div className="patient-composer-dock">
              <div className="patient-mic-center">
                <button
                  className={`patient-mic-circle ${recording ? "recording" : ""}`}
                  type="button"
                  onClick={() => void toggleRecording()}
                  disabled={!session || !!busy || escalated}
                  aria-label={recording ? "Stop recording" : "Use microphone"}
                  title={recording ? "Stop recording" : "Use microphone"}
                >
                  {recording ? <IconMicOff size={18} /> : <IconMic size={18} />}
                </button>
              </div>

              <form className="patient-chat-form" onSubmit={(event) => void sendTurn(event)}>
                <div className="patient-composer-pill">
                  <label className="sr-only" htmlFor="patient-message">
                    Your message
                  </label>
                  <input
                    id="patient-message"
                    value={draft}
                    onChange={(event) => setDraft(event.target.value)}
                    placeholder={
                      !session
                        ? "Start a conversation first"
                        : escalated
                          ? "Escalated to staff — routine chat paused"
                          : "Type a message or click Use microphone…"
                    }
                    disabled={unavailable}
                  />
                  <button
                    className="patient-send-pill"
                    type="submit"
                    disabled={!draft.trim() || unavailable}
                  >
                    Send
                    <IconSend size={12} />
                  </button>
                </div>
              </form>

              <div className="patient-human-row">
                <div className="patient-composer-meta">
                  {recording ? (
                    <span className="recording-status" role="status">
                      Recording from microphone… select Stop recording to transcribe.
                    </span>
                  ) : busy ? (
                    <span className="patient-busy" role="status">
                      {busy}…
                    </span>
                  ) : escalated ? (
                    <span className="patient-escalation" role="status">
                      Escalation queued for hospital staff
                    </span>
                  ) : (
                    <span>AUDIO STAYS LOCAL TO THIS DEVICE</span>
                  )}
                </div>
                <button
                  className="patient-human-pill"
                  type="button"
                  onClick={() => void requestHumanHelp()}
                  disabled={!session || !!busy || escalated}
                >
                  <IconAlertTriangle size={13} />
                  Request human assistance
                </button>
              </div>
            </div>
          </section>

          <section className="panel patient-identity" aria-label="Patient Verification">
            <div className="panel-header">
              <div>
                <h2 className="panel-title">
                  <IconUser size={16} />
                  Patient verification
                </h2>
                <p className="panel-subtitle">
                  Required once per call before booking or accessing patient records.
                </p>
              </div>
              {verifiedName ? (
                <StatusBadge tone="ok" icon={<IconCheckCircle size={12} />}>
                  Verified
                </StatusBadge>
              ) : (
                <StatusBadge tone="neutral" icon={<IconClock size={12} />}>
                  Pending
                </StatusBadge>
              )}
            </div>

            {verifiedName ? (
              <div>
                <p>
                  Verified for this session as <strong>{verifiedName}</strong>.
                </p>
                <button
                  className="btn"
                  type="button"
                  onClick={() => void loadAppointments()}
                  disabled={!!busy || escalated}
                >
                  <IconCalendar size={14} />
                  Show my appointments
                </button>
                {appointments.length > 0 && (
                  <ul className="patient-record-list">
                    {appointments.map((item) => (
                      <li key={item.booking_reference}>
                        <strong>{item.booking_reference}</strong> · {item.doctor_name} ·{" "}
                        {item.department_name} · {new Date(item.start_time).toLocaleString()}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ) : (
              <>
                <form className="patient-form" onSubmit={(event) => void lookupPatient(event)}>
                  <label>
                    Returning patient lookup
                    <select
                      value={lookupKey}
                      onChange={(event) => setLookupKey(event.target.value as typeof lookupKey)}
                      disabled={!session || !!busy || escalated}
                    >
                      <option value="phone_number">Phone number</option>
                      <option value="mrn">Medical record number</option>
                      <option value="email">Email</option>
                    </select>
                  </label>
                  <label>
                    {lookupKey === "phone_number"
                      ? "Phone number"
                      : lookupKey === "mrn"
                        ? "Medical record number"
                        : "Email"}
                    <input
                      value={lookupValue}
                      onChange={(event) => setLookupValue(event.target.value)}
                      placeholder={
                        lookupKey === "phone_number"
                          ? "+919876500001"
                          : lookupKey === "mrn"
                            ? "MRN-2026-00412"
                            : "patient@example.org"
                      }
                      required
                      disabled={!session || !!busy || escalated}
                    />
                  </label>
                  <button
                    className="btn"
                    type="submit"
                    disabled={!session || !!busy || escalated || !lookupValue.trim()}
                  >
                    Find my record
                  </button>
                </form>

                {verificationId && (
                  <form
                    className="patient-form patient-subform"
                    onSubmit={(event) => void verifyPatient(event)}
                  >
                    <p>
                      A one-time verification code was created. Enter it below to unlock
                      appointments. (In local dev mode only, a demo inbox preview appears below.)
                    </p>
                    {demoCode && <output className="demo-code">Local demo code: {demoCode}</output>}
                    <label>
                      One-time code
                      <input
                        value={otpCode}
                        onChange={(event) => setOtpCode(event.target.value)}
                        inputMode="numeric"
                        autoComplete="one-time-code"
                        required
                      />
                    </label>
                    <button className="btn btn-primary" type="submit" disabled={!!busy}>
                      Verify identity
                    </button>
                  </form>
                )}

                <details className="patient-registration">
                  <summary>New patient? Register with consent</summary>
                  <form className="patient-form" onSubmit={(event) => void registerPatient(event)}>
                    <label>
                      Full name
                      <input
                        value={registration.full_name}
                        onChange={(event) =>
                          setRegistration({ ...registration, full_name: event.target.value })
                        }
                        required
                        minLength={2}
                        disabled={!session || !!busy || escalated}
                      />
                    </label>
                    <label>
                      Date of birth
                      <input
                        type="date"
                        value={registration.date_of_birth}
                        onChange={(event) =>
                          setRegistration({ ...registration, date_of_birth: event.target.value })
                        }
                        required
                        disabled={!session || !!busy || escalated}
                      />
                    </label>
                    <label>
                      Gender
                      <select
                        value={registration.gender}
                        onChange={(event) =>
                          setRegistration({ ...registration, gender: event.target.value })
                        }
                        disabled={!session || !!busy || escalated}
                      >
                        <option value="UNDISCLOSED">Prefer not to say</option>
                        <option value="FEMALE">Female</option>
                        <option value="MALE">Male</option>
                        <option value="OTHER">Other</option>
                      </select>
                    </label>
                    <label>
                      Phone number
                      <input
                        value={registration.phone_number}
                        onChange={(event) =>
                          setRegistration({ ...registration, phone_number: event.target.value })
                        }
                        required
                        minLength={6}
                        disabled={!session || !!busy || escalated}
                      />
                    </label>
                    <label>
                      Email (optional)
                      <input
                        type="email"
                        value={registration.email}
                        onChange={(event) =>
                          setRegistration({ ...registration, email: event.target.value })
                        }
                        disabled={!session || !!busy || escalated}
                      />
                    </label>
                    <label className="patient-check">
                      <input
                        type="checkbox"
                        checked={registration.consent_recorded}
                        onChange={(event) =>
                          setRegistration({
                            ...registration,
                            consent_recorded: event.target.checked,
                          })
                        }
                        disabled={!session || !!busy || escalated}
                      />
                      I consent to creating a patient record and recording my details.
                    </label>
                    <label className="patient-check">
                      <input
                        type="checkbox"
                        checked={registration.explicit_confirmation}
                        onChange={(event) =>
                          setRegistration({
                            ...registration,
                            explicit_confirmation: event.target.checked,
                          })
                        }
                        disabled={!session || !!busy || escalated}
                      />
                      I confirm these details are correct and request registration.
                    </label>
                    <button
                      className="btn btn-primary"
                      type="submit"
                      disabled={
                        !session ||
                        !!busy ||
                        escalated ||
                        !registration.consent_recorded ||
                        !registration.explicit_confirmation
                      }
                    >
                      Register patient
                    </button>
                  </form>
                </details>
              </>
            )}
          </section>
        </div>

        <section className="panel patient-booking" aria-label="Appointment Booking">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">
                <IconCalendar size={16} />
                Find and book an appointment
              </h2>
              <p className="panel-subtitle">
                Checks live hospital availability and requires your explicit confirmation before booking.
              </p>
            </div>
            <StatusBadge tone="neutral" preserveCase>
              Booking requires verified identity and your confirmation
            </StatusBadge>
          </div>

          <div className="booking-stepper" aria-label="Booking progress">
            <div className={`booking-step ${step1Done ? "done" : session ? "active" : ""}`}>
              1. Share Request
            </div>
            <div className={`booking-step ${step2Done ? "done" : session ? "active" : ""}`}>
              2. Verify Identity
            </div>
            <div className={`booking-step ${step3Done ? "done" : availabilitySearched ? "active" : ""}`}>
              3. Choose Slot
            </div>
            <div className={`booking-step ${step4Done ? "done" : selectedSlot ? "active" : ""}`}>
              4. Confirm Booking
            </div>
            <div className={`booking-step ${step5Done ? "done" : ""}`}>5. Confirmed</div>
          </div>

          <form
            className="patient-booking-search"
            onSubmit={(event) => void loadAvailability(event)}
          >
            <label>
              Department
              <select
                value={departmentId}
                onChange={(event) => {
                  setDepartmentId(event.target.value);
                  setDoctorId("");
                }}
                disabled={!session || escalated}
              >
                <option value="">All departments</option>
                {departments.map((department) => (
                  <option key={department.department_id} value={department.department_id}>
                    {department.name}
                  </option>
                ))}
              </select>
            </label>

            {doctors.length > 0 && (
              <label>
                Doctor
                <select
                  value={doctorId}
                  onChange={(event) => setDoctorId(event.target.value)}
                  disabled={!session || escalated}
                >
                  <option value="">Any available doctor</option>
                  {filteredDoctors.map((doc) => (
                    <option key={doc.doctor_id} value={doc.doctor_id}>
                      {doc.full_name}
                    </option>
                  ))}
                </select>
              </label>
            )}

            <label>
              Date
              <input
                type="date"
                value={appointmentDate}
                onChange={(event) => setAppointmentDate(event.target.value)}
                disabled={!session || escalated}
              />
            </label>
            <button className="btn" type="submit" disabled={!session || !!busy || escalated}>
              Check actual availability
            </button>
          </form>

          {slots.length > 0 && (
            <div className="patient-slot-list">
              {slots.map((slot) => (
                <label
                  className={`patient-slot ${selectedSlot === slot.slot_id ? "selected" : ""}`}
                  key={slot.slot_id}
                >
                  <input
                    type="radio"
                    name="appointment-slot"
                    value={slot.slot_id}
                    checked={selectedSlot === slot.slot_id}
                    onChange={() => {
                      setSelectedSlot(slot.slot_id);
                      setBookingConfirmed(false);
                    }}
                    disabled={!verifiedName || !!busy || escalated}
                  />
                  <span>
                    <strong>{slot.doctor_name}</strong>
                    <br />
                    {slot.local_date} · {slot.local_start_time} ·{" "}
                    {slot.consultation_type.replaceAll("_", " ")}
                  </span>
                </label>
              ))}
            </div>
          )}

          {selectedSlot && (
            <div className="patient-confirm-booking">
              {!verifiedName && (
                <p>Verify or register your identity before selecting a booking.</p>
              )}
              <label className="patient-check">
                <input
                  type="checkbox"
                  checked={bookingConfirmed}
                  onChange={(event) => setBookingConfirmed(event.target.checked)}
                  disabled={!verifiedName || !!busy || escalated}
                />
                I explicitly confirm that ANVAYA should book the selected slot.
              </label>
              <button
                className="btn btn-primary"
                type="button"
                onClick={() => void bookAppointment()}
                disabled={!verifiedName || !bookingConfirmed || !!busy || escalated}
              >
                Confirm and book
              </button>
            </div>
          )}

          {booking && (
            <div className="patient-booking-result" role="status">
              <h3>Appointment confirmed · {booking.booking_reference}</h3>
              <p>
                {booking.doctor_name} · {booking.department_name} ·{" "}
                {new Date(booking.start_time).toLocaleString()}
              </p>
              {booking.preparation_instructions.length > 0 && (
                <ul>
                  {booking.preparation_instructions.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              )}
              <ul className="notification-status">
                {booking.notifications.map((item) => (
                  <li key={item.template_code}>
                    <strong>{item.template_code.replaceAll("_", " ")}:</strong> {item.message}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      </main>

      <ConfirmDialog
        open={endDialogOpen}
        title="End active conversation?"
        description="Ending this conversation revokes your session verification token cleanly. You can start a new session anytime."
        confirmLabel="End conversation"
        cancelLabel="Stay in session"
        busy={!!busy}
        onConfirm={() => void endConversation()}
        onCancel={() => setEndDialogOpen(false)}
      />
    </div>
  );
}
