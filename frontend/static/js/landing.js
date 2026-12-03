document.querySelector("#landing-sign-out").addEventListener("click", async () => {
  try {
    await fetch("/api/auth/logout", { method: "POST" });
  } finally {
    location.assign("/auth");
  }
});
