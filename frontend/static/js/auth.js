let mode = "login";
const form = document.querySelector("#account-form");
const submitButton = document.querySelector("#submit-button");
const message = document.querySelector("#message");

document.querySelectorAll("[data-mode]").forEach((button) => {
  button.addEventListener("click", () => {
    mode = button.dataset.mode;
    document.querySelectorAll("[data-mode]").forEach((item) => item.classList.toggle("active", item === button));
    submitButton.textContent = mode === "login" ? "Sign in" : "Create account";
    document.querySelector("#password-hint").textContent = mode === "login"
      ? "Use your account credentials."
      : "Use at least 8 characters.";
    document.querySelector("#password").autocomplete = mode === "login" ? "current-password" : "new-password";
  });
});
document.querySelector('[data-mode="login"]').classList.add("active");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  message.textContent = "";
  try {
    const response = await fetch(`/api/auth/${mode}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: document.querySelector("#username").value.trim(), password: document.querySelector("#password").value }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Could not complete sign in.");
    location.assign(result.redirect);
  } catch (error) {
    message.textContent = error.message;
  }
});
