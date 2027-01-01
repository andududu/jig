export function datasetButton(all) {
  const box = document.createElement("p");
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = "Download as a LeRobot dataset";
  const status = document.createElement("span");
  status.setAttribute("role", "status");
  button.onclick = async () => {
    button.disabled = true;
    status.textContent = " Recording both cameras. This can take a few minutes.";
    try {
      const runs = all.map(({config,passed})=>({config,passed}));
      const response = await fetch("/api/export", {method:"POST", headers:{"Content-Type":"application/json"},body:JSON.stringify({runs})});
      if (!response.ok) throw new Error((await response.json()).error);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await response.blob());
      link.download = "lerobot.zip";
      link.textContent = "Download as a LeRobot dataset (ZIP)";
      box.replaceChildren(link);
      link.click();
    } catch (error) {
      status.textContent = " " + error.message;
      button.disabled = false;
    }
  };
  box.append(button,status);
  return box;
}
