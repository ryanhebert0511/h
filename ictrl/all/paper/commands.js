// The lines a-Shell runs. An ashell: link hands one to the app; Copy is there for when it can't.
export const SITE = "https://ryanhebert0511.github.io/h/";
export const run = {
  "install": "curl -fsSL https://ryanhebert0511.github.io/h/install.sh | sh",
  "report": "mytools report",
  "last": "ictrl-ocr last"
};
export const ashell = (line) => "ashell:" + encodeURIComponent(line);
export const INSTALL = ashell(run.install);
