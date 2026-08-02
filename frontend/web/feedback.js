// Public submission page - pure HTTP client. Calls POST /classify and shows
// only a confirmation notification; the classification result itself is the
// system's concern, not something the submitter needs to see.

const BACKEND_URL = "http://localhost:8000";

const submitText = document.getElementById("submit-text");
const submitBtn = document.getElementById("submit-btn");
const submitBtnLabel = submitBtn.querySelector(".btn-label");
const submitError = document.getElementById("submit-error");
const notificationEl = document.getElementById("notification");
const notificationMessage = document.getElementById("notification-message");
const notificationClose = document.getElementById("notification-close");

submitBtn.addEventListener("click", async () => {
  const feedback = submitText.value.trim();
  if (!feedback) return;

  setSubmitLoading(true);
  submitError.hidden = true;

  try {
    const response = await fetch(`${BACKEND_URL}/classify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ feedback }),
    });

    if (!response.ok) {
      const errorBody = await response.json().catch(() => ({}));
      throw new Error(errorBody.detail || `Request failed (${response.status})`);
    }

    // The system handles classification - the submitter doesn't need to see
    // the result, just a confirmation their feedback went through.
    await response.json();
    submitText.value = "";
    showNotification("Thanks - your feedback has been submitted.", "success");
  } catch (err) {
    submitError.hidden = false;
    submitError.textContent = `Error: ${err.message}`;
    showNotification("Something went wrong submitting your feedback.", "error");
  } finally {
    setSubmitLoading(false);
  }
});

function setSubmitLoading(isLoading) {
  submitBtn.disabled = isLoading;
  submitBtnLabel.textContent = isLoading ? "Submitting..." : "Submit Feedback";
}

let notificationTimeout;

function showNotification(message, type = "success") {
  clearTimeout(notificationTimeout);
  notificationMessage.textContent = message;
  notificationEl.className = `notification ${type}`;

  notificationTimeout = setTimeout(() => {
    notificationEl.classList.add("hidden");
  }, 3500);
}

notificationClose.addEventListener("click", () => {
  clearTimeout(notificationTimeout);
  notificationEl.classList.add("hidden");
});
