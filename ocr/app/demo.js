// Made-up people and messages. Nobody here is real, and the numbers are from the range set aside for fiction.
import { local } from "./core.js?v=315f9fa0b3dd";
export function demoLog() {
  const L = [], put = (days, time, app, who, text, sent) => L.push([days, time, `${local(Date.now() - days * 864e5).slice(0, 10)} ${time} | ${app} | ${who} | ${text}${sent ? " | sent" : ""}`]);
  const F = "Facebook Dating", M = "Messenger", T = "Messages";
  const soon = new Date(Date.now() + 3 * 864e5).toLocaleDateString("en-US", { weekday: "long" });
  const met = new Date(Date.now() - 5 * 864e5).toLocaleDateString("en-US", { weekday: "long" });
  put(6, "19:02", F, "Ona", "You matched with Ona in Dating.");
  put(6, "19:20", F, "Ona", "Your fishing photo made me laugh, was that a boot?", 0);
  put(6, "19:41", F, "Ona", "It was a very old boot. I kept it.", 1);
  put(5, "12:15", F, "Ona", "Haha okay that is the best answer. Do you like crawfish or are you one of those", 0);
  put(5, "18:30", F, "Ona", "Easier by text, my cell is 504-555-0177", 0);
  put(20, "20:10", M, "Greta Brooks", "So good to run into you at the market", 0); put(20, "20:32", M, "Greta Brooks", "You too! You still owe me that recipe", 1);
  put(19, "08:05", M, "Greta Brooks", "Sending it tonight, promise", 0); put(18, "21:15", M, "Greta Brooks", "Okay here it is: two sticks of butter and no regrets", 0); put(18, "21:18", M, "Greta Brooks", "That explains a lot", 1);
  put(12, "17:40", M, "Greta Brooks", "Made it. Kids ate all of it", 1); put(12, "17:55", M, "Greta Brooks", "Told you!", 0); put(9, "10:22", M, "Greta Brooks", "Are you going to the lights on the river this weekend?", 0); put(9, "11:03", M, "Greta Brooks", "Thinking about it, are you?", 1);
  put(2, "19:25", M, "Greta Brooks", `Dinner ${soon} at 7? That patio place by the lake`, 0);
  put(15, "13:00", T, "Kim Lee", "Hey its Kim from the boat ramp", 0); put(15, "13:20", T, "Kim Lee", "Hey Kim! How did the motor turn out?", 1); put(14, "09:12", T, "Kim Lee", "Fixed! It was the fuel line like you said", 0); put(14, "09:30", T, "Kim Lee", "Told you. Next one is a beer", 1);
  put(7, "18:05", T, "Kim Lee", `Coffee ${met} at 10am?`, 1); put(7, "18:44", T, "Kim Lee", "Yes! See you there", 0); put(3, "15:10", T, "Kim Lee", "That was fun. What are you up to next week?", 0); put(3, "15:12", T, "Kim Lee", "I have two tickets for the game", 0);
  put(1, "21:07", T, "Lena Ruiz", "You missed a call from Lena Ruiz"); put(1, "21:09", T, "Lena Ruiz", "Sorry pocket dial! But since I have you, how was the move?", 0);
  put(11, "16:00", T, "Lena Ruiz", "Need any help on moving day?", 0); put(11, "16:20", T, "Lena Ruiz", "I might take you up on that", 1);
  put(4, "07:50", F, "Ruth", "Good morning! Your profile says you bake. True or false", 0); put(4, "12:01", F, "Ruth", "True, but only bread", 1); put(4, "12:20", F, "Ruth", "Only bread is the correct answer", 0); put(0, "08:15", F, "Ruth", "Do you do sourdough or the easy kind?", 0);
  put(10, "22:40", M, "Paula Poe", "Hello dear I am traveling for work and my card is blocked, can you send me a gift card and I pay you back", 0);
  put(8, "20:00", F, "Bea", "I liked your last trip photos, where was that?", 0); put(8, "20:30", F, "Bea", "Grand Isle, last fall", 1); put(8, "20:41", F, "Bea", "It was so quiet out there. Have you been?", 1);
  put(13, "19:00", M, "Zia Fontaine", "I am seeing someone now so please don't message me anymore", 0);
  put(1, "09:30", F, "Zadie", "Zadie liked you in Dating."); put(16, "18:10", T, "Greta Brooks", "New number, it's Greta. 225-555-0142", 0); put(16, "18:15", T, "Greta Brooks", "Saved it!", 1);
  return L.sort((a, b) => b[0] - a[0] || a[1].localeCompare(b[1])).map((x) => x[2]).join("\n") + "\n";
}
export const demoMore = () => [
  { id: "demo-voice", kind: "voice", name: "Voice message from Kim.m4a", size: 181000, added: local(), taken: local(Date.now() - 3 * 864e5), lines: 3, text: JSON.stringify({ parts: [{ from: 0, to: 4, text: "Hey, it's Kim. I'm in the car so this is easier." }, { from: 4, to: 9, text: "The game starts at six, so if we leave by five we can park close." }, { from: 9, to: 12, text: "Call me back when you get a second. Bye!" }] }) },
  { id: "demo-paper", kind: "paper", name: "Water bill.pdf", size: 88000, added: local(), taken: local(Date.now() - 6 * 864e5), lines: 8, text: JSON.stringify({ lines: ["RIVER PARISH WATER", "Account No: 44871", "Bill date: December 18, 2026", "Service $41.20", "Tax $3.30", "Total due $44.50", "Questions? Call 225-555-0111", "Payment due by " + new Date(Date.now() + 9 * 864e5).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })], found: { phones: [{ value: "+12255550111", shown: "225-555-0111", line: "7" }], dates: [{ value: "2026-12-18", shown: "December 18, 2026", line: "3" }, { value: local(Date.now() + 9 * 864e5).slice(0, 10), shown: new Date(Date.now() + 9 * 864e5).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" }), line: "8" }], total: [{ value: "44.50", shown: "$44.50", line: "6" }], refs: [{ value: "44871", shown: "Account No: 44871", line: "2" }] }, hidden: ["RIVER PARISH WATER", "Account No: 44871", "Bill date: December 18, 2026", "Service $41.20", "Tax $3.30", "Total due $44.50", "Questions? Call [phone]"] }) }];
