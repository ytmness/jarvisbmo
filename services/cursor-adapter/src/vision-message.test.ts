import { describe, expect, it } from "vitest";

/** Mirror of real.ts mapping — kept here so tests do not import @cursor/sdk. */
export function toSdkUserMessage(input: {
  prompt: string;
  images?: Array<{ data: string; mime_type: string; width: number; height: number }>;
}) {
  const sdkImages =
    input.images?.map((img) => ({
      data: img.data,
      mimeType: img.mime_type,
      dimension: { width: img.width, height: img.height },
    })) ?? [];
  if (sdkImages.length > 0) {
    return { text: input.prompt, images: sdkImages };
  }
  return input.prompt;
}

describe("SDKUserMessage serialization", () => {
  it("passes plain string prompt when no images", () => {
    expect(toSdkUserMessage({ prompt: "hello" })).toBe("hello");
  });

  it("maps wire images to SDKUserMessage shape", () => {
    const msg = toSdkUserMessage({
      prompt: "describe window",
      images: [
        {
          data: "aGVsbG8=",
          mime_type: "image/png",
          width: 320,
          height: 240,
        },
      ],
    });
    expect(msg).toEqual({
      text: "describe window",
      images: [
        {
          data: "aGVsbG8=",
          mimeType: "image/png",
          dimension: { width: 320, height: 240 },
        },
      ],
    });
  });

  it("preserves multiple images in order", () => {
    const msg = toSdkUserMessage({
      prompt: "multi",
      images: [
        { data: "one", mime_type: "image/png", width: 1, height: 1 },
        { data: "two", mime_type: "image/jpeg", width: 2, height: 2 },
      ],
    });
    expect(msg).toMatchObject({
      text: "multi",
      images: [
        { data: "one", mimeType: "image/png", dimension: { width: 1, height: 1 } },
        { data: "two", mimeType: "image/jpeg", dimension: { width: 2, height: 2 } },
      ],
    });
  });
});
