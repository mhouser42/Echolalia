# Echolalia
<div align="center">
    <img src="resources/img/profile_pic_1.png"
    alt="Echolalia Profile Pic" width="400">
</div>

#### *"Generally speaking: Expect nothing but nightmarish obscenities to be born when human heads come together in intercourse."*
― Thomas Ligotti, My Work is Not Yet Done: Three Tales of Corporate Horror

# Emergent Horror Storytelling for Discord  
##### `Echolalia 0.8`

Echolalia is a **Discord-integrated storytelling bot** that leverages **Large Language Models (LLMs)** to generate **emergent cosmic horror narratives** from user conversations.

Users edit narrative settings and pick from a long list of phobias when creating character profiles. The bot uses these fear metadata tags to pull relevant excerpts from [The Magnus Archives](https://rustyquill.com/show/the-magnus-archives/) transcripts and [Thomas Ligotti](https://en.wikipedia.org/wiki/Thomas_Ligotti) short stories to influence its writing. As conversations continue, Echolalia's "hunger" system with rise, and unique creatures are generated to hunt down characters and replace them with uncanny doppelgängers.

I'm hoping this project will be of interest to roleplaying communities, horror enthusiasts, and experimental AI storytellers who seek an immersive, unsettling experience.

---

# Table of Contents

- [Installation and Configuration](#installation-and-configuration)
  - [System Requirements](#system-requirements)
  - [Step-by-Step Installation](#step-by-step-installation)
    - [1. Clone the Repository](#1-clone-the-repository)
    - [2. Navigate to the Project Directory](#2-navigate-to-the-project-directory)
    - [3. Create a Virtual Environment (Recommended)](#3-create-a-virtual-environment-recommended)
      - [Option 1: Using venv](#option-1-using-venv)
      - [Option 2: Using Conda](#option-2-using-conda)
    - [4. Install Dependencies](#4-install-dependencies)
    - [5. Set Up an LLM Provider API Key](#5-set-up-an-llm-provider-api-key)
    - [Environment Setup via `.env`](#environment-setup-via-env)
    - [6. Install and Configure MongoDB](#6-install-and-configure-mongodb)
      - [Option A: Local Installation](#option-a-local-installation)
      - [Option B: Cloud (Atlas)](#option-b-cloud-atlas)
    - [7. Populate the Database with `db_upload.py`](#7-populate-the-database-with-db_uploadpy)
  - [Configuration Files](#configuration-files)
    - [`config.py`](#configpy)
      - [Customizing LLM Providers](#customizing-llm-providers)
      - [(Optional) Image Generation](#optional-image-generation)
      - [Modifying Bot Behavior and Tone](#modifying-bot-behavior-and-tone)
    - [`data/system_prompt.md`](#datasystem_promptmd)

- [Usage](#usage)
  - [Setting Up the Discord Bot](#setting-up-the-discord-bot)
  - [Populating the Database with `db_upload.py`](#populating-the-database-with-db_uploadpy)
  - [Activating the Bot in Channels](#activating-the-bot-in-channels)
    - [Initial Channel Activation](#initial-channel-activation)
    - [Admin Command](#admin-command)
  - [Running Echolalia](#running-echolalia)
  - [Settings](#settings)
  - [Character Profiles](#character-profiles)

- [Core Narrative Mechanics](#core-narrative-mechanics)
  - [The Hunger System](#the-hunger-system)
  - [Creature Generation and Feeding Events](#creature-generation-and-feeding-events)
  - [Consumption of Users](#consumption-of-users)

- [Command Reference](#command-reference)
  - [User Commands](#user-commands)
  - [Admin Commands](#admin-commands)
  - [Notes on Admin Overrides](#notes-on-admin-overrides)

- [Additional Information](#additional-information)
  - [License](#license)
  - [Podcast / Web Sources](#podcast--web-sources)
  - [Books by Thomas Ligotti](#books-by-thomas-ligotti)
  - [Contact](#contact)


# Installation and Configuration

## System Requirements:
- **Operating System**: Windows, macOS, or Linux
- **Python Version**: 3.10 or higher (earlier versions may lack required async features)
- **Dependencies**: Listed in `requirements.txt`
- **External Services**:
  - Discord Developer Account
  - MongoDB instance (local or cloud)
  - API key from one of the supported LLM providers:
    - [Hugging Face Inference API](https://huggingface.co/inference-api)
    - [Mistral AI API](https://docs.mistral.ai/)
    - [GEMINI API](https://ai.google.dev/gemini-api/docs)


---

## Step-by-Step Installation

### 1. **Clone the Repository**:
Open your terminal or command prompt and clone the Echolalia repository:

```bash
git clone https://github.com/mhouser42/echolalia.git
```

### 2. **Navigate to the Project Directory**:
Move into the newly cloned directory:

```bash
cd echolalia
```

### 3. **Create a Virtual Environment (Recommended)**:
To isolate dependencies, create a virtual environment using either `venv` or `conda`.

##### Option 1: Using `venv`
###### Create the Virtual Environment:
```bash
python -m venv echolalia_env
```

###### Activate the Virtual Environment:
- **macOS/Linux**:
```bash
source echolalia_env/bin/activate
```
- **Windows**:
```bash
echolalia_env\Scripts\activate
```

##### Option 2: Using Conda
###### Create the Conda Environment:
```bash
conda create -n echolalia python=3.10
```

Ensure you use Python 3.10 or higher.

###### Activate the Conda Environment:
```bash
conda activate echolalia
```

#### 4. **Install Dependencies**
Install all required Python packages using pip:

```bash
pip install -r requirements.txt
```

### 5. **Set Up an LLM Provider API Key**
Choose one of the supported LLM providers and obtain an API key.

##### Supported Providers:
- **[Mistral AI API](https://docs.mistral.ai/)**
- **[Hugging Face Inference API](https://huggingface.co/inference-api)**
- **[Gemini API](https://ai.google.dev/gemini-api/docs/api-key)**

You can also point at any **OpenAI-compatible proxy** (for example, a custom gateway or commercial proxy service) using the `proxy` provider.


Once you have your API key:

### Environment Setup via `.env`

To run Echolalia, you need to create a `.env` file for your environment variables.

#### 1. Copy the Example Files

There is a template with all required keys: `.env.example`

Run this command in your project root to create your own `.env` file:

```bash
cp .env.example .env
```

you will also want to do the same for your personal `config.json`:

```bash
cp resources/data/config/config.json.example resources/data/config/config.json 
```

#### 2. Fill in Your Credentials

Open `.env` in a text editor and replace each value with your actual credentials:

```env
DISCORD=<YOUR_DISCORD_KEY>

HUGGINGFACE=<YOUR_HUGGINGFACE_KEY>
MISTRAL=<YOUR_MISTRAL_KEY>
GEMINI=<YOUR_GEMINI_KEY>
PROXY=<YOUR_PROXY_KEY>

MISTRAL_IMG=<YOUR_MISTRAL_IMG_KEY>
GEMINI_IMG=<YOUR_GEMINI_IMG_KEY>
PROXY_IMG=<YOUR_PROXY_IMG_KEY>

LANGGRAPH=<YOUR_LANGRAPH_KEY>
MONGODB=<YOUR_MONGODB_URI>
```

**Only one LLM provider is required** (e.g., `MISTRAL`, `HUGGINGFACE`, `GEMINI`, or a `PROXY` key). Leave unused fields blank or commented out with `#`.

##### Where to Get Each Key:
- **DISCORD**: [Discord Developer Portal](https://discord.com/developers/applications) → Bot → "Copy Token"
- **MISTRAL**: [console.mistral.ai/api-keys](https://console.mistral.ai/api-keys/)
- **HUGGINGFACE**: [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens)
- **GEMINI**: [https://ai.google.dev/gemini-api/docs/api-key](https://ai.google.dev/gemini-api/docs/api-key)
- 
- **LANGGRAPH**: smith.langchain.com → API Keys
- **MONGODB**: 
  - **Local**: `mongodb://localhost:27017/echolalia`
  - **Atlas**: `mongodb+srv://user:pass@cluster.mongodb.net/echolalia`

### 6. **Install and Configure MongoDB**
Echolalia uses **MongoDB** to persistently store:
- User profiles (names, pronouns, biographies)
- Registered fears
- Channel settings and narrative contexts
- Bot state (e.g., hunger level, active creatures)

##### Option A: Local Installation
1. Download and install MongoDB Community Edition: [https://www.mongodb.com/try/download/community](https://www.mongodb.com/try/download/community)
2. Start the MongoDB service:
   - On macOS/Linux: `mongod`
   - On Windows: Start the MongoDB service via Services or run `mongod.exe`

##### Option B: Cloud (Atlas)
For remote deployment, use **MongoDB Atlas**:
1. Sign up at [https://www.mongodb.com/cloud/atlas](https://www.mongodb.com/cloud/atlas)
2. Create a free cluster
3. Get your connection string (e.g., `mongodb+srv://username:password@cluster.mongodb.net/?retryWrites=true&w=majority`)
4. Update the `MONGODB_URI` in `config.py`

#### 7. **Populate the Database with `db_upload.py`**
After setting up MongoDB, you must populate it with core data using the provided script.

1. Find the `resources/data/db/` directory.
2. Open `echolalia_db.users.json`
   - modify the `admin` user profile with your credentials. If you do not know your `user_id`, you can replace `admin_username` with your default username and the bot will connect that profile to your account after your first message. 
3. Run the upload script:

```bash
python scripts/db_upload.py
```

### Expected Data Files:

- `echolalia_db.fear_entities.json`: Predefined fear entities from the Magnus Archives.
- `echolalia_db.fears.json`: List of fear metadata tags.
- `echolalia_db.ligotti_paragraphs.json`: Ligotti stories broken down into paragraphs
- `echolalia_db.ligotti_stories.json`: Full texts of Ligotti stories.
- `echolalia_db.statements.json`: Collection of Magnus Archive Statements
- `echolalia_db.users.json`: Optional default user profiles. Should contain an Echolalia user entry. Follow format to create new entries.

#### Note: <u>I highly recommend adding your user profile to `echolalia_db.users.json` before upload </u>


---

### Configuration Files

Echolalia’s behavior is controlled through several configuration files.

#### `config.py`:
Main configuration file containing:
- LLM provider settings
- *(OPTIONAL)* Image provider settings
- MongoDB connection URI
- Bot behavior parameters
- Default narrative tones and themes

##### Customizing LLM Providers

Edit the configuration file (pathway `resources/data/config/config.json`) to switch between providers.

###### Example: Mistral

```json
{
  "llm": {
    "provider": "mistral",
    "model": "mistral-medium-2508",
    "api_url": "",
    "proxy_key_name": "",
    "max_tokens": 1500,
    "temperature": 0.85,
    "top_p": 0.98,
    "max_response_length": 1000,
    "use_quantization": true,
    "load_in_8bit": true,
    "load_in_4bit": false,
    "additional_params": {}
  }
}
```
###### Example: Hugging Face
```json
{
  "llm": {
    "provider": "huggingface",
    "model": "Qwen/Qwen2.5-7B-Instruct",
    "api_url": "",
    "proxy_key_name": "",
    "max_tokens": 512,
    "temperature": 0.7,
    "top_p": 0.95,
    "max_response_length": 1000,
    "use_quantization": false,
    "load_in_8bit": false,
    "load_in_4bit": false,
    "additional_params": {
      "parameters": {
        "repetition_penalty": 1.05
      }
    }
  }
}
```

###### Example: Gemini

```json
{
  "llm": {
    "provider": "gemini",
    "model": "gemini-2.5-flash",
    "api_url": "",
    "proxy_key_name": "GEMINI",
    "max_tokens": 1500,
    "temperature": 0.85,
    "top_p": 0.98,
    "max_response_length": 1500,
    "additional_params": {}
  }
}
```

###### Example: Proxy (Advanced)
When `provider` is set to `proxy`, Echolalia will send `chat/completions` requests to where you set your `api_url`. Use 
the API key from the environment variable named in `proxy_key_name` (by default `PROXY`).

```json
{
  "llm": {
    "provider": "proxy",
    "model": "gpt-4.1-mini",
    "api_url": "https://your-proxy-host/v1/chat/completions",
    "proxy_key_name": "PROXY",
    "max_tokens": 1500,
    "temperature": 0.8,
    "top_p": 0.95,
    "max_response_length": 1000,
    "use_quantization": false,
    "load_in_8bit": false,
    "load_in_4bit": false,
    "additional_params": {}
  }
}
```
You can add as many proxy connections as you like this way to `.env`.

```dotenv
DISCORD=<YOUR_DISCORD_KEY>

HUGGINGFACE=<YOUR_HUGGINGFACE_KEY>
MISTRAL=<YOUR_MISTRAL_KEY>
GEMINI=<YOUR_GEMINI_KEY>

OPENROUTER=<YOUR_OPENROUTER_KEY>
GROQCLOUD=<YOUR_GROQCLOUD_KEY>

MISTRAL_IMG=<YOUR_MISTRAL_IMG_KEY>
GEMINI_IMG=<YOUR_GEMINI_IMG_KEY>
PROXY_IMG=<YOUR_PROXY_IMG_KEY>

LANGGRAPH=<YOUR_LANGRAPH_KEY>
MONGODB=<YOUR_MONGODB_URI>
```

###### (Optional) Image Generation
While disabled by default, Echolalia supports optional image generation for certain events. You can enable by modifying
your `config.json` file:

###### Example: Mistral
```json
{
  "use_img": true,
  "img": {
    "provider": "mistral",
    "model": "mistral-medium-2505",
    "api_url": null,
    "proxy_key_name": "MISTRAL_IMG",
    "width": 768,
    "height": 1024,
    "steps": 20,
    "cfg_scale": 7.0,
    "sampler_name": "",
    "batch_size": 1,
    "additional_params": {}
  }
}
```
If you have a working Mistral, the example settings above should work as is.
Your `MISTRAL_IMG` key can be the same as your `MISTRAL` key, but I would recommend creating separate ones. The same rule applies to Gemini keys, but Gemini-Flash's image generation requires you to set up billing. 
If you are using a customizable proxy you will need set `api_url` to an appropriate endpoint.

This feature is *Experimental*, so results may very. Please reach out or submit a pull request if you encounter any issues.


##### Modifying Bot Behavior and Tone

#### `data/system_prompt.txt`:
Contains the **core instructions and narrative voice** given to the LLM. It includes the bot's persona and generation instructions
You can customize this file with extra-instructions regarding tone or bot output.

#### `data/img_prompt.txt`
Modify this if you would like to stylize the images created. Empty by default.

---

# Usage

## Setting Up the Discord Bot

1. Go to the [Discord Developer Portal](https://discord.com/developers/applications)
2. Click **New Application**
3. Name it (e.g., "Echolalia")
4. Navigate to **Bot** > **Add Bot**
5. Copy the **Token** and save it securely (you’ll use it in `auth.txt` if separate from LLM key)
6. Under **Privileged Gateway Intents**, enable:
   - **Presence Intent**
   - **Server Members Intent**
   - **Message Content Intent**
7. Invite the bot to your server using the OAuth2 URL generator:
   - Scopes: `bot`
   - Permissions: `Send Messages`, `Read Message History`, `Manage Roles`, `View Channel`

---

## Running Echolalia

### Initial Channel Activation

By default, Echolalia does **not** listen in any channel. You will need to add the name of your initial channels to `config.json`located
 in `resources/data/config`.

```json
{
  "initial_channels" : ["EXAMPLE-CHANNEL"]
}
```

You can then activate future channels with the admin command in any active channel.

#### Admin Command:
```bash
!activate the-haunted-tower
```

This enables Echolalia to observe and narrate in `horror-chat`. Only users with admin privileges can run this command.

To deactivate:
```bash
!deactivate the-haunted-tower
```


Once installation and configuration are complete, start the bot:

```bash
python main.py
```

If everything is set up correctly, you should see:

```
[Echolalia] Bot is online and ready.
Connected to MongoDB at mongodb://localhost:27017
LLM Provider: mistral | Model: mistral-medium-2508
```

The bot will now appear online in Discord and begin listening to messages in activated channels.


## Settings

Each channel should have a **narrative setting** that sets the scene.

### Set the Setting:
```bash
!setsetting A decaying Victorian mansion, its halls filled with whispering portraits.
```

Echolalia will use this context to color its narration. For example:
> _"The portrait of Lady Whitmore watches as Alice walk the hall. Her eyes follow. In the dark corridor, something scrapes against the wainscoting."_ 

Use atmospheric, sensory-rich descriptions for best results.

---

## Character Profiles

You can create and customize a character profile with the follow user commands.

#### Register Your Name:
```bash
!addname Alice
```

#### Add Aliases:
```bash
!addalias Aly
```

#### Set Pronouns:
```bash
!setpronouns she her hers 
```

#### Write a Bio:
```bash
!setbio A recent inheritor of her great aunts estate. Prone to night terrors. 
```

#### Register Fears:
```bash
!addfear spiders
!addfear the-dark worms
```
---

# Core Narrative Mechanics

## The Hunger System

Echolalia has a **global hunger level** that increases over time and with user activity.

- Starts at `0.0`, max is `5.0`
- Increases by `0.1` per message batch
- The rate of hunger increase can be changed in `config.json`

Admins can check hunger:
```bash
!hunger
```

You can also change the hunger rate and global hunger in `config.json`.

---

## Creature Generation and Feeding Events

When hunger reaches certain thresholds, the bot will target whichever user has been commenting the most, and generate a unique creature based on the user's fears.

Example:
> _"A shape, half-buried in the muck—a figure curled in on itself, trembling. Its limbs were too many, too jointed, wrapped around a torso that pulsed faintly beneath a tattered shawl. The thingwept, a wet, clicking sound, like chitin scraping against chitin. It lifted its head—her* head—and Tanya’s stomach lurched. The face was a mirror, but wrong. The eyes were black and faceted, reflecting not her own face, but something wearing it, something that had learned her expressions the way a maggot learns the curves of a corpse."_ 


---

## Consumption of Users

When a user is consumed:
- They are marked as "consumed" in the database
- Their messages are no longer processed for narration


# Command Reference

## User Commands

| Command | Description |
|--------|-------------|
| `!help [command]` | Show help for all user commands, or details for a specific command. Admins can use `!help : admin`, `!help : all`, or `!help : <command>` to view admin help. |
| `!about` | Show information about Echolalia and basic usage hints. |
| `!setting` | Show the current narrative setting for this channel. |
| `!editsetting <setting_text>` | Update this channel’s narrative setting. |
| `!myinfo` | View your full profile (names, bio, fears, pronouns, etc.). |
| `!names <username>` | View the names stored for another user. |
| `!mynames` | View all names stored for you. |
| `!mybio` | Show your current biography. |
| `!info <username> [section]` | View another user’s profile. Optional `section` can limit info (e.g. `names`, `bio`, `fears`), otherwise shows all. |
| `!fears` | List all fears recognized by the bot (global fear vocabulary). |
| `!myfears` | Show your currently registered fears. |
| `!addname <name>` | Add an additional name to your profile. Case-insensitive; reuses existing if only casing changes. Admin override: `!addname : <username> <name>`. |
| `!removename <name\|all>` | Remove a name from your profile, or `all` to clear every name. Admin override: `!removename : <username> <name\|all>`. |
| `!setbio <text>` | Set your biography. Admin override: `!setbio : <username> <bio text>`. |
| `!prefer <name>` | Set your preferred name (moved to front of the name list). Admin override: `!prefer : <username> <name>`. |
| `!pronouns <subj> <obj> <poss>` | Set your pronouns, e.g. `!pronouns they them theirs`. Admin override: `!pronouns : <username> <subj> <obj> <poss>`. |
| `!addfear <fear1> [fear2] ...` | Add one or more fears to your profile, using the canonical fear list (with DB/config fallback). `all` adds every available fear. Admin override: `!addfear : <username> <fear1> ...`. |
| `!removefear <fear1>[, fear2...]` | Remove one or more fears from your profile (or `all` to clear them). Supports comma- or space-separated fears, with fuzzy matching on expanded fear phrases. Admin override: `!removefear : <username> <fear text\|all>`. |
| `!forget` | Mark yourself to be forgotten on bot shutdown. Admin override: `!forget : <username>`. |
| `!remember` | Ensure the bot remembers you across restarts (clears `forget_on_shutdown`). Admin override: `!remember : <username>`. |
| `!isadmin` | Check your admin status. Admins can use `!isadmin : <username>` to inspect another user’s admin cache/db state and auto-fix the cache. |

---

## Admin Commands

These require you to be marked as an admin (`is_admin` in the DB / cache).

| Command                                | Description |
|----------------------------------------|-------------|
| `!setadmin : <username> <true\|false>` | Grant or revoke admin status for a user and refresh the admin cache. |
| `!activate [#channel]`                 | Enable Echolalia in the given channel (or the current one) and add it to the active-channel list in config. |
| `!deactivate [#channel]`               | Disable active processing in the given/current channel (but keep it in the watch list). |
| `!removechannel [#channel]`            | Completely remove a channel from the bot’s watch list and channel settings. |
| `!activechannels`                      | List all channels currently active (where Echolalia is listening). |
| `!channels`                            | List all channels the bot can see on the server. |
| `!as : <username> <message>`           | Queue a message as if it were from another user, feeding it into the bot’s message queue/batching system. |
| `!hunger`                              | Display the current global hunger value with flavor text based on severity. |
| `!sethunger : <float>`                 | Set the global hunger level directly. |
| `!sethunger : <username> <float>`      | Set a specific user’s hunger level. |
| `!status : <username>`                 | Check whether the specified user is currently marked as consumed. |
| `!setstatus : <username> <status>`     | Set a user’s consumed flag without generating an event. Status can be `true`, `false`, `t`, `f`, or `consumed` (not case sensitive). |
| `!creature : <username>`               | Generate a creature based on a user’s fears and current setting, queuing an LLM-generated description and storing it as a pending creature. |
| `!consume : <username>`                | Trigger a feeding event: generate (or reuse) a creature, then consume the target user, updating hunger and user state. |
| `!regurgitate : <username>`            | Regurgitate (restore) a previously consumed user. |
| `!doppel : <username>`                 | If no doppelganger exists: summarize the user and create a doppelganger, then generate a “reveal” event. If one exists: generate a new message spoken by the doppelganger using recent channel context. |
---

### Notes on Admin Overrides

The following *user* commands support the colon `: username` syntax for admins to target other users:

`!addname`, `!removename`, `!prefer`, `!pronouns`,  
`!setbio`, `!addfear`, `!removefear`, `!remember`, `!forget`, `!isadmin`.

Admins can see a full help list by typing `!help :`



---

# Additional Information

## License
Echolalia is available under the MIT License.
```
Echolalia: Emergent Horror Story Telling

Copyright (c) 2024 Matt Adam-Houser

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

**Podcast / Web Sources**

Rusty Quill. (n.d.). *The Magnus Archives* [Podcast]. Rusty Quill. https://rustyquill.com/show/the-magnus-archives/

Snarp. (n.d.). *The Magnus Archives transcripts* [Website]. https://snarp.github.io/magnus_archives_transcripts/


**Books by Thomas Ligotti**

Ligotti, T. (1986). *Songs of a dead dreamer*. Carroll & Graf.

Ligotti, T. (1991). *Grimscribe: His lives and works*. Carroll & Graf.

Ligotti, T. (2006). *Teatro grottesco*. Mythos Books.

## Contact
For questions, feedback, or collaboration:
- **Email:** [mhouser42@gmail.com](mailto:mhouser42@gmail.com)
- **GitHub:** [@mhouser42](https://github.com/mhouser42)
---