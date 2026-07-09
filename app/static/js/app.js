document.addEventListener("DOMContentLoaded", () => {
  const fileInput = document.querySelector('input[type="file"]');
  const submitBtn = document.querySelector('.upload-form button');
  if (!fileInput || !submitBtn) return;

  fileInput.addEventListener("change", () => {
    if (fileInput.files.length > 0) {
      submitBtn.textContent = `Upload & Process (${fileInput.files[0].name})`;
    } else {
      submitBtn.textContent = "Upload & Process";
    }
  });
});
