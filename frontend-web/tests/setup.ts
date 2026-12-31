import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";
afterEach(cleanup);
// jsdom has no media playback engine. Real decoding and playback are checked
// in the browser suite; unit tests can spy on this media boundary.
HTMLMediaElement.prototype.play = async function () {};
HTMLMediaElement.prototype.pause = function () {};
HTMLDialogElement.prototype.showModal = function () {
  this.setAttribute("open", "");
};
HTMLDialogElement.prototype.close = function () {
  this.removeAttribute("open");
};
