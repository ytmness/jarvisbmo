import { z } from "zod";

export const AudioDeviceKindSchema = z.enum(["input", "output", "duplex"]);

export const AudioDeviceSchema = z
  .object({
    device_id: z.string(),
    name: z.string(),
    host_api: z.string(),
    max_input_channels: z.number().int(),
    max_output_channels: z.number().int(),
    default_sample_rate: z.number().int(),
    kind: AudioDeviceKindSchema,
    available: z.boolean(),
    signature: z.string(),
    index_hint: z.number().int().nullable().optional(),
  })
  .strict();

export const VadConfigSchema = z
  .object({
    start_threshold: z.number(),
    end_threshold: z.number(),
    min_speech_ms: z.number().int(),
    silence_to_end_ms: z.number().int(),
    pre_padding_ms: z.number().int(),
    post_padding_ms: z.number().int(),
    max_utterance_ms: z.number().int(),
  })
  .strict();

export const AudioCaptureConfigSchema = z
  .object({
    device_signature: z.string().nullable().optional(),
    sample_rate: z.number().int(),
    channels: z.number().int(),
    sample_format: z.literal("pcm_s16le"),
    frame_ms: z.number().int(),
    buffer_capacity_frames: z.number().int(),
    max_duration_ms: z.number().int(),
    push_to_talk: z.boolean(),
    vad: VadConfigSchema,
  })
  .strict();

export const TranscriptionRequestSchema = z
  .object({
    utterance_id: z.string(),
    model_name: z.string(),
    language: z.string(),
    language_mode: z.enum(["fixed", "auto"]),
    technical_prompt: z.string().nullable().optional(),
    beam_size: z.number().int(),
    deadline_ms: z.number().int(),
    cancellation_token: z.string().nullable().optional(),
  })
  .strict();

export const TranscriptionResultSchema = z
  .object({
    utterance_id: z.string(),
    status: z.enum(["completed", "cancelled", "timeout", "error", "model_missing"]),
    text: z.string().nullable().optional(),
    language: z.string().nullable().optional(),
    audio_duration_ms: z.number().int(),
    inference_duration_ms: z.number().int(),
    real_time_factor: z.number().nullable().optional(),
    segments: z.array(z.record(z.unknown())),
    error_code: z.string().nullable().optional(),
    error_message: z.string().nullable().optional(),
  })
  .strict();

export const SpeechRequestSchema = z
  .object({
    text: z.string().min(1).max(4000),
    voice_id: z.string().nullable().optional(),
    language: z.string(),
    rate: z.number().int(),
    volume: z.number().int(),
    session_id: z.string(),
    request_id: z.string(),
    deadline_ms: z.number().int(),
  })
  .strict();

export const SpeechResultSchema = z
  .object({
    status: z.enum(["completed", "cancelled", "error", "voice_missing"]),
    voice_used: z.string().nullable().optional(),
    started_at: z.string().nullable().optional(),
    finished_at: z.string().nullable().optional(),
    duration_ms: z.number().int(),
    error_code: z.string().nullable().optional(),
    error_message: z.string().nullable().optional(),
  })
  .strict();
