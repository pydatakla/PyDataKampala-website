from django.contrib.auth import get_user_model
from django.db.models import Q
from django.shortcuts import render
from .models import Event, Page, RSVP


PAGE_CONTENT = {
    'about': {
        'title': 'About',
        'eyebrow': 'About PyData Kampala',
        'heading': 'A welcoming home for data and Python in Kampala.',
        'intro': 'PyData Kampala brings together people who work with or are curious about data, Python, and open source.',
        'section_label': 'Our approach',
        'section_heading': 'A community shaped by sharing.',
        'sections': [
            {
                'title': 'Open to every level',
                'description': 'Whether you are taking your first steps or have years of experience, your questions and perspective belong here.',
            },
            {
                'title': 'Learn by sharing',
                'description': 'Talks, discussion, and practical knowledge help turn individual experience into community learning.',
            },
            {
                'title': 'Rooted in Kampala',
                'description': 'We make space for local experiences and ideas across Uganda’s data and technology community.',
            },
        ],
        'callout_heading': 'Curious about the people who make up this community?',
        'action_label': 'Meet the community',
        'action_route': 'community',
    },
    'community': {
        'title': 'Community',
        'eyebrow': 'People make PyData',
        'heading': 'A community grows when everyone can contribute.',
        'intro': 'Students, practitioners, researchers, and curious learners come together around Python, data, and open-source ideas.',
        'section_label': 'A place for you',
        'section_heading': 'Different backgrounds. Shared curiosity.',
        'sections': [
            {
                'title': 'Learners',
                'description': 'Build confidence, ask questions, and learn alongside people at different stages of their journey.',
            },
            {
                'title': 'Practitioners',
                'description': 'Share techniques, lessons, and challenges from your work with data and software.',
            },
            {
                'title': 'Open-source contributors',
                'description': 'Explore collaborative ways to improve tools, share knowledge, and support the wider ecosystem.',
            },
        ],
        'callout_heading': 'Bring your curiosity and find your place here.',
        'action_label': 'Get involved',
        'action_route': 'join',
    },
    'events': {
        'title': 'Events',
        'eyebrow': 'Meet, learn, contribute',
        'heading': 'Good things happen when we get together.',
        'intro': 'PyData Kampala events are a way to exchange ideas, learn from one another, and connect with people working across data and Python.',
        'section_label': 'Ways to take part',
        'section_heading': 'Make the next gathering yours.',
        'sections': [
            {
                'title': 'Join the conversation',
                'description': 'Come ready to listen, ask questions, and connect with others who are exploring similar topics.',
            },
            {
                'title': 'Share an idea',
                'description': 'A lesson learned, a project in progress, or a question can all start a useful community discussion.',
            },
            {
                'title': 'Help shape events',
                'description': 'Suggest topics and formats that make community gatherings more useful and welcoming.',
            },
        ],
        'callout_heading': 'Have an idea for a talk or activity?',
        'action_label': 'Get involved',
        'action_route': 'join',
    },
    'resources': {
        'title': 'Explore PyData',
        'eyebrow': 'Explore the ecosystem',
        'heading': 'Tools and ideas are better when knowledge is shared.',
        'intro': 'PyData connects people exploring Python, data science, and open-source software across the data journey.',
        'section_label': 'Topics we explore',
        'section_heading': 'A broad toolkit for working with data.',
        'sections': [
            {
                'title': 'Python',
                'description': 'Explore the language and workflows used to analyze data, automate tasks, and build useful tools.',
            },
            {
                'title': 'Data science',
                'description': 'Share approaches for understanding data, testing ideas, and communicating findings.',
            },
            {
                'title': 'Open source',
                'description': 'Learn from open tools and take part in the collaborative work that makes them possible.',
            },
        ],
        'callout_heading': 'Want to explore these topics with others?',
        'action_label': 'See events',
        'action_route': 'events',
    },
    'join': {
        'title': 'Get involved',
        'eyebrow': 'Your next step',
        'heading': 'Bring your curiosity. Help shape the community.',
        'intro': 'There are many ways to take part in PyData Kampala, whether you are ready to share an idea or simply want to learn.',
        'section_label': 'Start where you are',
        'section_heading': 'A few ways to get involved.',
        'sections': [
            {
                'title': 'Attend and participate',
                'description': 'Join a gathering, meet other members, and contribute questions or ideas to the conversation.',
            },
            {
                'title': 'Share what you know',
                'description': 'Offer a short talk, demonstrate a project, or share a useful lesson from your work.',
            },
            {
                'title': 'Help the community grow',
                'description': 'Suggest a topic, welcome new people, or help make a future activity happen.',
            },
        ],
        'callout_heading': 'Start by finding an event that interests you.',
        'action_label': 'Explore events',
        'action_route': 'events',
    },
    'meetups': {
        'title': 'Monthly Meetups',
        'eyebrow': 'Explore together',
        'heading': 'Fresh ideas and shared learning, every month.',
        'intro': 'PyData Kampala meetups bring people together to explore data science, statistics, machine learning, AI, and the tools behind them.',
        'section_label': 'What to expect',
        'section_heading': 'Learn through talks, demos, and discussion.',
        'sections': [
            {
                'title': 'Community talks',
                'description': 'Hear local practitioners share techniques, projects, and lessons from their work with data.',
            },
            {
                'title': 'Practical demonstrations',
                'description': 'Explore tools and workflows through demonstrations, including R techniques and statistical computing.',
            },
            {
                'title': 'Open discussion',
                'description': 'Ask questions, exchange perspectives, and connect with others interested in data and technology.',
            },
        ],
        'callout_heading': 'Join the next meetup and learn with the community.',
        'action_label': 'Get involved',
        'action_route': 'join',
    },
    'open-source': {
        'title': 'Open-Source & Local Projects',
        'eyebrow': 'Collaborate and build',
        'heading': 'Use open tools to work on locally meaningful challenges.',
        'intro': 'Collaborate on R packages, statistical projects, and locally relevant datasets while growing your skills alongside other practitioners.',
        'section_label': 'Build together',
        'section_heading': 'Turn shared ideas into useful work.',
        'sections': [
            {
                'title': 'Contribute to R packages',
                'description': 'Learn how to collaborate on open-source R tools, improve documentation, and share reusable code.',
            },
            {
                'title': 'Explore local datasets',
                'description': 'Work with locally relevant data and make useful resources easier for the community to discover and use.',
            },
            {
                'title': 'Apply data to real challenges',
                'description': 'Bring statistical computing and data science to questions that matter to people and organizations in the region.',
            },
        ],
        'callout_heading': 'Have an idea or project you would like to share?',
        'action_label': 'Get involved',
        'action_route': 'join',
    },
}


def home(request):
    return render(request, 'home.html')


def content_page(request, page_slug):
    return render(request, 'content_page.html', {'page': PAGE_CONTENT[page_slug]})


def r_community(request):
    return render(request, 'r_community.html')


def admin_search(request):
    query = request.GET.get('q', '').strip()
    events = Event.objects.none()
    pages = Page.objects.none()
    rsvps = RSVP.objects.none()
    users = get_user_model().objects.none()

    if query:
        events = Event.objects.filter(
            Q(title__icontains=query) | Q(location__icontains=query) | Q(summary__icontains=query)
        ).order_by('-start_date')[:20]
        pages = Page.objects.filter(
            Q(title__icontains=query) | Q(slug__icontains=query) | Q(heading__icontains=query)
        ).order_by('title')[:20]
        rsvps = RSVP.objects.filter(
            Q(full_name__icontains=query) | Q(email__icontains=query) | Q(organization__icontains=query)
        ).select_related('event').order_by('-created_at')[:20]
        users = get_user_model().objects.filter(
            Q(username__icontains=query) | Q(first_name__icontains=query) |
            Q(last_name__icontains=query) | Q(email__icontains=query)
        ).order_by('username')[:20]

    return render(request, 'admin/search.html', {
        'query': query,
        'events': events,
        'pages': pages,
        'rsvps': rsvps,
        'users': users,
    })
