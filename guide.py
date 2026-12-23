"""
The written walk-through for setting up the relay server, for someone who has never used
DigitalOcean. The app serves it at /relay-guide and it opens in the Mac's browser. It holds no
secrets and nothing about this church. Keep it in step with the app's buttons and checked against
DigitalOcean's own pages (last checked December 2026).
"""

HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Set up the relay server · SundayBridge</title>
<style>
body{margin:0;background:#0b0715;color:#f3efff;font:15px/1.6 -apple-system,BlinkMacSystemFont,Inter,sans-serif}
main{max-width:680px;margin:0 auto;padding:32px 20px 80px}
h1{font-size:24px;margin:0 0 6px}
h2{font-size:17px;margin:34px 0 8px;padding-top:18px;border-top:1px solid #ffffff1f}
a{color:#c9a6ff}
li{margin:6px 0}
code{background:#ffffff14;border-radius:5px;padding:1px 6px;overflow-wrap:anywhere}
.dim{color:#b6adca}
.note{border-left:3px solid #8b3ff0;background:#ffffff0d;border-radius:0 8px 8px 0;padding:10px 14px;margin:14px 0}
</style>
</head>
<body><main>
<h1>Set up the relay server</h1>
<p class="dim">For the first time only. You need this once for the church, not once per campus.</p>

<p>Phones can't connect to your campus Mac directly. A small rented computer on the internet, called
a <b>droplet</b> at DigitalOcean, passes the captions along. One droplet serves every campus.</p>

<div class="note">Do this outside service times. You need: a payment card, a campus Mac with
SundayBridge open, and about half an hour.</div>

<h2>1. Make a DigitalOcean account</h2>
<ol>
<li>Go to <a href="https://cloud.digitalocean.com/" target="_blank" rel="noopener noreferrer">cloud.digitalocean.com</a> and sign up.</li>
<li>Add a payment method when asked. Use a card and an email address the church controls, not only one person's.</li>
<li>Turn on two-step sign-in in your account settings.</li>
</ol>

<h2>2. Get this Mac's SSH key</h2>
<p>An SSH key is how this Mac signs in to the droplet without a password.</p>
<ol>
<li>In SundayBridge, open the gear, then <b>Campuses</b>, then <b>SSH key</b>.</li>
<li>If it says there is no key, press <b>Create a key</b>.</li>
<li>Press <b>Copy key only</b>. Leave SundayBridge open.</li>
</ol>

<h2>3. Create the droplet</h2>
<ol>
<li>In DigitalOcean, open <b>Create</b>, then <b>Droplets</b>.</li>
<li><b>Region:</b> choose the one closest to your church.</li>
<li><b>Image:</b> under <b>OS</b>, choose <b>Ubuntu</b>, version <b>24.04 (LTS)</b>.</li>
<li><b>Size:</b> choose a shared CPU, Basic, Regular plan with 1 GB of memory. It was about $6 a month when this was written. If you are also asked for a configuration type, choose <b>Bundled</b>.</li>
<li><b>Authentication:</b> choose <b>SSH Keys</b>, press <b>Add SSH Key</b>, paste the key you copied into <b>Public Key</b>, give it a name such as the campus Mac's, and save. Make sure it is ticked.</li>
<li>Leave <b>Public IPv4 address</b> on. Nothing else is needed.</li>
<li>Give it a name such as <code>captions-relay</code> and press <b>Create Droplet</b>.</li>
<li>When it is ready, copy its <b>IP address</b>. It looks like <code>203.0.113.5</code>. Wait two or three more minutes while it finishes starting.</li>
</ol>
<div class="note">Use this droplet for captions only. Setting up a campus replaces its web server settings.</div>

<h2>4. Connect the Mac to the droplet</h2>
<ol>
<li>In DigitalOcean, click the droplet's name, go to <b>Access</b>, and launch the <b>Droplet Console</b>. A black window opens.</li>
<li>In SundayBridge, under <b>SSH key</b>, press <b>Copy command</b>. Paste it into the black window and press Return.</li>
<li>The last line it prints includes a <b>fingerprint</b> starting <code>SHA256:</code>.</li>
<li>In SundayBridge, set <b>Relay server</b> to <code>root@</code> followed by the IP address, for example <code>root@203.0.113.5</code>.</li>
<li>Press <b>Test the connection</b>. The first time, it shows a fingerprint. Compare it with the one in the black window. Press <b>It matches: trust this server</b> only if they are the same.</li>
<li>You should see <b>Connected. This Mac can set up campuses.</b></li>
</ol>

<h2>5. Choose the web address</h2>
<p>This is the first part of the link phones open. Pick one:</p>
<ul>
<li><b>Your church's domain (better):</b> ask whoever manages your website to add an <b>A record</b>, for example <code>captions.yourchurch.org</code>, pointing at the droplet's IP address. It can take a while to start working.</li>
<li><b>A temporary address (for testing):</b> use the IP address followed by <code>.sslip.io</code>, for example <code>203.0.113.5.sslip.io</code>. There is nothing to set up. It relies on a free outside service, so move to your own domain before depending on it.</li>
</ul>
<div class="note">Changing the address later changes every campus's link, so anything printed with the old link stops working.</div>

<h2>6. Add your first campus</h2>
<ol>
<li>In SundayBridge, make sure captions are not running, then press <b>Set up this campus</b>.</li>
<li><b>Campus:</b> a short name in lower case, such as <code>north</code>. It becomes the end of the link.</li>
<li><b>Relay server:</b> <code>root@</code> and the IP address. <b>Domain of the link:</b> the address from step 5.</li>
<li>Press <b>Check the server</b>, read any warning, then <b>Set up</b>. The first time takes a few minutes. If it fails on a brand new droplet, wait a few minutes and try again.</li>
<li>Check that <b>Relay</b> says connected and <b>Publish to viewers</b> is ticked.</li>
<li>Open the link on a phone using cellular data, start captions, and speak.</li>
</ol>

<h2>7. Get told if it stops working</h2>
<ol>
<li>In SundayBridge, copy the <b>Uptime check link</b>.</li>
<li>In DigitalOcean, open <b>Monitoring</b>, then <b>Uptime</b>, and press <b>Create Uptime Check</b>.</li>
<li>Choose <b>HTTPS</b>, paste the link, name it after the campus, and create it.</li>
<li>On the check's page, press <b>Create Uptime Alert</b>, choose the downtime alert, and add the email addresses to tell.</li>
</ol>
<p class="dim">One check is included with an account. Check the price before adding one for each campus.</p>

<h2>More campuses later</h2>
<p>On each new campus Mac, with SundayBridge open:</p>
<ol>
<li>Press <b>SSH key</b>, create a key if asked, and do step 4 above on that Mac. This needs someone who can sign in to DigitalOcean.</li>
<li>Press <b>Set up this campus</b> and fill it in as in step 6, with a new campus name and the same domain.</li>
</ol>
<ul>
<li>Setting up a campus updates and restarts all of them, so do it outside every campus's service times.</li>
<li>Update SundayBridge on that Mac first. An older copy would put older code on the server for every campus.</li>
<li>If a Mac should not be able to change the server, use a campus file instead: on a connected Mac, under <b>Campuses</b>, choose <b>Make a file for another Mac</b>, take the file across, and there choose <b>Use a campus file on this Mac</b>. The file is a key: delete other copies, and never give two Macs the same file.</li>
</ul>

<h2>A website for every campus</h2>
<p>Once your campuses are set up, <b>Set up the website</b>, also under <b>Campuses</b>, adds a private website that
shows all of them. It needs an Organization Administrator in Planning Center, and its own address:</p>
<ul>
<li><b>With your church's domain:</b> ask for a second <b>A record</b>, for example <code>monitor.captions.yourchurch.org</code>, pointing at the same IP address.</li>
<li><b>With a temporary address:</b> put <code>monitor.</code> in front of it. There is nothing to set up.</li>
</ul>

<h2>If something goes wrong</h2>
<ul>
<li><b>The server refused the key:</b> repeat step 4, pasting the whole command in one go.</li>
<li><b>The console will not paste properly:</b> check that nothing is missing or split onto two lines, or type Ctrl+C and paste again.</li>
<li><b>This Mac doesn't recognise the server:</b> press <b>SSH key</b>, then <b>Test the connection</b>.</li>
<li><b>The server is not showing the key this Mac remembers:</b> stop. Unless you rebuilt the droplet yourself, ask for help.</li>
<li><b>The link does not open:</b> if you used your own domain, check the A record points at the droplet and give it more time.</li>
</ul>
</main></body></html>
"""
