// Optional host-side UI verification with Playwright and Chromium.
const {chromium} = require("playwright-core")
const assert = require("node:assert/strict")
const fs = require("node:fs")
const out = "artifacts/phase3/" + (process.env.P3_BATCH || fs.readFileSync("artifacts/phase3/current", "utf8").trim())

async function verify(page) {
  await page.goto("http://127.0.0.1:18000/")
  await page.getByText("5046", {exact:true}).waitFor()
  const values = await page.locator("b").allTextContents()
  assert.deepEqual(values, ["board", "5000", "5046", "2"])
  assert.match(await page.locator("p").innerText(), /h753zi.*9.*74.*2026-12-19T12:46:08/)
  await page.screenshot({path:out + "/latest.png"})
  await page.locator("input").fill("absent")
  await page.getByRole("button").click()
  await page.getByText("查無裝置資料").waitFor()
  assert.equal(await page.locator("article").count(), 0)
  console.log("Latest page PASS")
}

async function dashboard(page) {
  const host = "http://127.0.0.1:13000"
  const password = fs.readFileSync(out+"/.env","utf8").match(/^P3_UI=(.*)$/m)[1]
  const auth = await page.request.post(host+"/login",{data:{user:"admin",password}})
  assert.equal(auth.status(),200)
  const {cases} = JSON.parse(fs.readFileSync(out+"/dashboard.json"))
  const from = Date.parse("2026-12-19T08:30:00Z"), to = from + 180000
  const urls = []
  for (const {cycle,raw,sample} of cases) {
    const {device_id,run_id,cycle_id,seq,source,actual_ms,expected_ms} = cycle
    const url = host+"/d/edgesense-trace/trace?var-device="+device_id+"&var-run="+run_id+"&from="+from+"&to="+to
    const path = "http://127.0.0.1:18000/v1/devices/"+device_id+"/runs/"+run_id
    await page.goto(url)
    const event = page.locator('a[href="'+path+'/events/'+seq+'"]')
    await event.waitFor()
    const graph = page.locator(".u-over").first()
    await graph.waitFor()
    const time = Date.parse(sample.received_at)
    await page.waitForFunction(() => document.querySelector(".u-over")?.clientWidth > 300)
    const box = await graph.boundingBox()
    const position = {x:box.width*(time-from)/(to-from),y:seq===53 ? box.height-25 : 30}
    await graph.hover({position})
    await page.waitForTimeout(300)
    await graph.click({position})
    const link = page.getByText("查看該點週期",{exact:true}).first()
    await link.click({timeout:5000})
    await page.waitForURL("**var-point="+time+"&**")
    await page.keyboard.press("Escape")
    await page.mouse.move(5,5)
    await page.waitForFunction(() => document.querySelectorAll('a[href*="/events/"]').length===2)
    await event.waitFor()
    if (seq === 71 && fs.existsSync(out+"/diagnostics.json")) {
      const record = JSON.parse(fs.readFileSync(out+"/diagnostics.json")).find(
        row => row.device_id === device_id && row.run_id === run_id && row.seq === seq)
      const lock = JSON.parse(fs.readFileSync(out+"/model.json"))
      const prediction = fs.readFileSync(out+"/A_predictions.csv","utf8").split("\n").find(
        line => line.startsWith(cycle_id+",validation,"+lock.name+","))
      assert.deepEqual(record.scores, prediction.trim().split(",").slice(-3).map(Number))
      assert.equal(record.model_version,lock.model_version)
      for (const value of [record.model_version,...record.scores]) {
        await page.getByText(String(value),{exact:true}).first().waitFor()
      }
    }
    const details = await page.locator("body").innerText()
    for (const value of [source,actual_ms,expected_ms,JSON.stringify(raw.payload.missing_seconds),
                         cycle.skip_reason || "完整"]) {
      assert.ok(details.split("\n").includes(String(value)), "Missing "+value)
    }
    for (const [target, expected] of [["events/"+seq,raw],["events/"+sample.seq,sample],["cycles/"+cycle_id,cycle]]) {
      const href = await page.locator('a[href="'+path+'/'+target+'"]').first().getAttribute("href")
      const result = await page.request.get(href)
      assert.equal(result.status(),200)
      assert.deepEqual((await result.json()).payload, expected.payload)
    }
    urls.push({device_id,run_id,seq,url:page.url(),details})
    await page.screenshot({path:out+"/trace-"+seq+".png"})
    console.log("Grafana PASS", device_id, run_id, seq)
  }
  fs.writeFileSync(out+"/screens.json",JSON.stringify(urls,null,2)+"\n")
}

async function main() {
  const browser = await chromium.launch()
  try {
    const page = await browser.newPage({viewport:{width:1580, height:1080}})
    await verify(page)
    await dashboard(page)
  } finally {await browser.close()}
}
main().catch(err => {console.error(err); process.exitCode=1})
