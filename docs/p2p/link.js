/* SPDX-License-Identifier: GPL-3.0-only */
/* 手機和電腦直接連線（WebRTC）。公開的 Nostr 中繼站只幫兩台裝置找到彼此：連線資料先用 QR code 裡的密鑰加密，照片不經過中繼站。 */
import {joinRoom} from "./trystero.mjs?v=4973e09b";
export const newKey = () => [...crypto.getRandomValues(new Uint8Array(20))].map(b => b.toString(16).padStart(2, "0")).join("");
export const goodKey = k => /^[0-9a-f]{40}$/.test(k || "");
/* key 前 8 碼是房號，其餘是密碼。hi：電腦報到；pic：手機傳照片；note：電腦回報進度 */
export function open(key) {
  const room = joinRoom({appId: "nightcast-cam", password: key.slice(8), identity: "none", maxReceiveBytes: 2e7, relayConfig: {warnOnRelayFailure: false}}, key.slice(0, 8));
  return {room, hi: room.makeAction("hi"), pic: room.makeAction("pic"), note: room.makeAction("note")};
}
